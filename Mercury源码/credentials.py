"""Protect the user's connection secret. No external executable or plaintext fallback."""
import base64, ctypes as c, sys, uuid

def dpapi(data,protect):
    class Blob(c.Structure):
        _fields_=[('size',c.c_uint32),('ptr',c.c_void_p)]
    buf=c.create_string_buffer(data)
    src=Blob(len(data),c.addressof(buf))
    dst=Blob()
    fn=c.windll.crypt32.CryptProtectData if protect else c.windll.crypt32.CryptUnprotectData
    if not fn(c.byref(src),None,None,None,None,1,c.byref(dst)):
        raise c.WinError()
    try:return c.string_at(dst.ptr,dst.size)
    finally:c.windll.kernel32.LocalFree(c.c_void_p(dst.ptr))

def keychain(key,op,data=None):
    sec=c.CDLL('/System/Library/Frameworks/Security.framework/Security')
    name=b'org.mercury.mysql'
    account=str(uuid.UUID(key)).encode()
    args=(None,len(name),name,len(account),account)
    item=c.c_void_p()
    length=c.c_uint32()
    buf=c.c_void_p()
    if op=='add':
        err=sec.SecKeychainAddGenericPassword(*args,len(data),data,None)
    else:
        err=sec.SecKeychainFindGenericPassword(*args,c.byref(length),c.byref(buf),c.byref(item))
        if not err:
            try:
                if op=='read':return c.string_at(buf,length.value)
                err=sec.SecKeychainItemDelete(item)
            finally:
                sec.SecKeychainItemFreeContent(None,buf)
                c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation').CFRelease(item)
    if err:raise ValueError(f'无法访问钥匙串 / Keychain error {err}')

def store(password):
    data=password.encode('utf-8')
    if sys.platform=='win32':return base64.b64encode(dpapi(data,True)).decode()
    if sys.platform!='darwin':raise RuntimeError('No credential provider')
    key=str(uuid.uuid4())
    keychain(key,'add',data)
    return key

def retrieve(ref):
    raw=dpapi(base64.b64decode(ref,validate=True),False) if sys.platform=='win32' else keychain(ref,'read')
    return raw.decode('utf-8')

def discard(ref):
    if ref and sys.platform=='darwin':keychain(ref,'delete')
