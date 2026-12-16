Unicode true
Name "Nightshift"
OutFile "Nightshift.exe"
Icon "Nightshift.ico"
RequestExecutionLevel user
SilentInstall silent
AutoCloseWindow true
SetCompressor zlib
CRCCheck force
!include "x64.nsh"

Section
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "Nightshift requires 64-bit Windows 10 or 11."
    Quit
  ${EndIf}
  InitPluginsDir
  SetOutPath "$PLUGINSDIR\Nightshift"
  File /r "runtime\*"
  ClearErrors
  ExecWait '"$PLUGINSDIR\Nightshift\python.exe" -B -X utf8 "$PLUGINSDIR\Nightshift\win_launch.py"' $0
  IfErrors failed
  StrCmp $0 0 done
  failed:
    MessageBox MB_OK|MB_ICONSTOP "Nightshift exited unexpectedly. Check free space and access to your local app data folder."
  done:
    SetOutPath "$TEMP"
SectionEnd
