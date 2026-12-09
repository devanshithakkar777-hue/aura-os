; AURA installer hooks (Tauri NSIS). Keeps the program and your data in different folders.
;   Program: %LOCALAPPDATA%\Programs\AURA      Data: %LOCALAPPDATA%\AURA  (never touched by install/uninstall)

!macro NSIS_HOOK_PREINSTALL
  ; Tauri's per-user default is %LOCALAPPDATA%\<productName>, which is AURA's DATA folder.
  ; Installing there would let an update or uninstall touch your data, so redirect it.
  ${If} $INSTDIR == "$LOCALAPPDATA\AURA"
    StrCpy $INSTDIR "$LOCALAPPDATA\Programs\AURA"
  ${EndIf}
  ; Older builds installed the program into the data folder: remove only the program files there.
  ; Runs on every install (also upgrades that already use Programs\AURA); your data subfolders are never touched.
  ${If} $INSTDIR != "$LOCALAPPDATA\AURA"
    Delete "$LOCALAPPDATA\AURA\AURA.exe"
    Delete "$LOCALAPPDATA\AURA\aura-desktop.exe"
    Delete "$LOCALAPPDATA\AURA\${MAINBINARYNAME}.exe"
    Delete "$LOCALAPPDATA\AURA\uninstall.exe"
    RMDir /r "$LOCALAPPDATA\AURA\backend"
  ${EndIf}
  CreateDirectory "$INSTDIR"
  SetOutPath "$INSTDIR"
  ; Start from a clean backend folder so files from an older version never linger.
  RMDir /r "$INSTDIR\backend"
!macroend

!macro NSIS_HOOK_POSTINSTALL
  ; If Start with Windows is on, point it at the exe just installed (it may still name an old folder or a
  ; development build). Off stays off: the installer never turns it on by itself.
  ReadRegStr $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "${PRODUCTNAME}"
  ${If} $0 != ""
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "${PRODUCTNAME}" '"$INSTDIR\${MAINBINARYNAME}.exe" --minimized'
  ${EndIf}
!macroend
