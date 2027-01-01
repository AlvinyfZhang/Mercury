Unicode True
!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"
!include "WinVer.nsh"
Name "Mercury 2.0 RC1"
OutFile "${WORK}/final/Mercury-Windows-${NAME}-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\Mercury"
RequestExecutionLevel user
SetCompressor /FINAL zlib

SetDatablockOptimize off
Icon "${WORK}/win/runtime/Mercury.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\app\Mercury.exe"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "SimpChinese"
LangString wrongOS ${LANG_ENGLISH} "This installer requires ${OSNAME}."
LangString wrongOS ${LANG_SIMPCHINESE} "此安装包需要 ${OSNAME}。"
LangString runtime ${LANG_ENGLISH} "Microsoft VC++ components are missing. Download the signed installer directly from Microsoft? You can also install it offline and retry."
LangString runtime ${LANG_SIMPCHINESE} "缺少微软 VC++ 运行库。是否从微软官网下载并打开已签名的安装程序？也可离线安装该运行库后重试。"
Function .onInit
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\Mercury"
!ifdef ARM
  ${IfNot} ${IsNativeARM64}
    MessageBox MB_ICONSTOP "$(wrongOS)"
    Abort
  ${EndIf}
  ReadRegStr $0 HKLM "SOFTWARE\Microsoft\Windows NT\CurrentVersion" "CurrentBuildNumber"
  ${If} $0 < 22000
    MessageBox MB_ICONSTOP "$(wrongOS)"
    Abort
  ${EndIf}
!else
  ${IfNot} ${IsNativeAMD64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "$(wrongOS)"
    Abort
  ${EndIf}
!endif
FunctionEnd
Section "Mercury"
  SetShellVarContext current
  SetOutPath "$INSTDIR\app"
  File /r /x "interactive_ui_tests.exe" /x "setup.exe" /x "elevated_tracing_service.exe" /x "__pycache__" "${WORK}/win/runtime/*"
  File /oname=Mercury.exe "${WORK}/win/Mercury-${CPU}.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Mercury" "DisplayName" "Mercury"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Mercury" "DisplayVersion" "2.0.0-rc.1"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Mercury" "DisplayIcon" "$INSTDIR\app\Mercury.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Mercury" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  nsExec::ExecToLog '"$INSTDIR\app\python.exe" -X utf8 -c "import onnxruntime,tesserocr"'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_YESNO|MB_ICONQUESTION "$(runtime)" IDYES installrt
    Abort
    installrt:
    InitPluginsDir
    SetOutPath "$PLUGINSDIR"
    File "runtime.ps1"
    ExecWait '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -File "$PLUGINSDIR\runtime.ps1"' $0
    SetOutPath "$INSTDIR\app"
  ${EndIf}
  nsExec::ExecToLog '"$INSTDIR\app\python.exe" -X utf8 "$INSTDIR\app\preflight.py"'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_ICONSTOP "Mercury could not load all required libraries. Check Microsoft Visual C++ x64 and retry. https://aka.ms/vs/17/release/vc_redist.x64.exe"
    Abort
  ${EndIf}
  CreateShortcut "$SMPROGRAMS\Mercury.lnk" "$INSTDIR\app\Mercury.exe" "" "$INSTDIR\app\Mercury.ico"
  CreateShortcut "$DESKTOP\Mercury.lnk" "$INSTDIR\app\Mercury.exe" "" "$INSTDIR\app\Mercury.ico"
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\Mercury"
  Delete "$SMPROGRAMS\Mercury.lnk"
  Delete "$DESKTOP\Mercury.lnk"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Mercury"
  RMDir /r "$INSTDIR\app"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
