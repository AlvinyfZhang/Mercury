"""Only left button transitions; do not intercept, suppress or replay clicks."""
import ctypes as c
from ctypes import wintypes as w
import sys, subprocess,time,os
from pathlib import Path
from urllib.parse import urlsplit

BROWSERS={'chrome.exe','msedge.exe','firefox.exe','brave.exe','vivaldi.exe','opera.exe'}
class Triple:
    def __init__(self):self.points=[]
    def click(self,hwnd,x,y,now):
        self.points=[p for p in self.points if p[0]==hwnd and now-p[3]<=.65 and abs(x-p[1])<=6 and abs(y-p[2])<=6]
        self.points.append((hwnd,x,y,now))
        if len(self.points)==3:self.points.clear();return True
        return False

def powershell(script):
    binary=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    p=subprocess.run([str(binary),'-NoLogo','-NoProfile','-NonInteractive','-STA','-Command',
        '[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false);'+script],
        capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=900)
    if p.returncode:raise RuntimeError('Windows UI Automation unavailable')
    return p.stdout.decode('utf-8-sig').strip()

def picker(pdf):
    return powershell("Add-Type -AssemblyName System.Windows.Forms;"+
        ("$d=New-Object Windows.Forms.OpenFileDialog;$d.Filter='PDF|*.pdf';$d.Multiselect=$true;if($d.ShowDialog() -eq 'OK'){$d.FileNames}" if pdf else
         "$d=New-Object Windows.Forms.FolderBrowserDialog;if($d.ShowDialog() -eq 'OK'){$d.SelectedPath}")).splitlines()

def address(hwnd):
    # Limit lookup to address bar controls, never read arbitrary page textboxes.
    url=powershell(r"""
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$a=[System.Windows.Automation.AutomationElement]
$el=$a::FromHandle([IntPtr]HWND_NUMBER)
$cond=New-Object System.Windows.Automation.PropertyCondition($a::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
foreach($edit in $el.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond)){
 if($edit.Current.IsPassword){continue}
 if($edit.Current.AutomationId -notmatch '^(urlbar-input|addressEditBox|addressEdit|omnibox)$' -and $edit.Current.Name -notmatch '^(地址栏|地址和搜索栏|搜索或输入地址|Address and search bar|Search or enter address|Address bar)'){continue}
 $value=$edit.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
 if($value -match '^https?://'){[Console]::WriteLine($value);break}
 if($value -match '^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(/.*)?$'){[Console]::WriteLine('https://'+$value);break}
}
""".replace('HWND_NUMBER',str(int(hwnd))))
    if not url or '\n' in url or urlsplit(url).username is not None:raise ValueError('请粘贴网址 / Paste the URL manually')
    return url

def watch(callback,enabled,until):
    ui,k=c.windll.user32,c.windll.kernel32
    ui.GetForegroundWindow.restype=w.HWND
    ui.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
    k.OpenProcess.restype=w.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
    k.CloseHandle.argtypes=[w.HANDLE]
    clicks=Triple()
    prev=False
    registered=ui.RegisterHotKey(None,931,0x4003,ord('G'))
    try:
        while not until.wait(.009):
            msg=w.MSG()
            key=registered and ui.PeekMessageW(c.byref(msg),None,0x0312,0x0312,1)
            down=bool(ui.GetAsyncKeyState(1)&0x8000)
            edge=down and not prev
            prev=down
            if not key and not (enabled() and edge):continue
            win=ui.GetForegroundWindow()
            pt=w.POINT()
            if not win or not ui.GetCursorPos(c.byref(pt)):continue
            if not key and not clicks.click(win,pt.x,pt.y,time.monotonic()):continue
            pid=w.DWORD()
            ui.GetWindowThreadProcessId(win,c.byref(pid))
            handle=k.OpenProcess(0x1000,False,pid)
            if not handle:continue
            buf=c.create_unicode_buffer(32768)
            try:
                if not k.QueryFullProcessImageNameW(handle,0,buf,c.byref(w.DWORD(len(buf)))):continue
                path=Path(buf.value)
                if path.name.lower() not in BROWSERS or path==Path(os.environ['MERCURY_BROWSER']):continue
            finally:k.CloseHandle(handle)
            callback(win)
    finally:
        if registered:ui.UnregisterHotKey(None,931)
