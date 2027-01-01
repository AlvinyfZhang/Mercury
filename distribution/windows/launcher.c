#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>
int WINAPI wWinMain(HINSTANCE a,HINSTANCE b,PWSTR cmd,int show){
    WCHAR dir[32768],exe[32768],line[]=L"pythonw.exe -X utf8 desktop.py";
    DWORD n=GetModuleFileNameW(NULL,dir,32768);
    if (!n || n>32740 || !wcsrchr(dir,L'\\'))return 2;
    *wcsrchr(dir,L'\\')=0;
    wcscpy(exe,dir);wcscat(exe,L"\\pythonw.exe");
    STARTUPINFOW si={.cb=sizeof(si)};
    PROCESS_INFORMATION pi={0};
    if(!CreateProcessW(exe,line,NULL,NULL,FALSE,0,NULL,dir,&si,&pi)){
        MessageBoxW(NULL,L"Mercury could not start. Please check the Windows version and installation.",L"Mercury",MB_ICONERROR);return 1;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}
