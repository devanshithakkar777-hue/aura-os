; AURA installer hooks (Tauri NSIS). Keeps the program and your data in different folders.
;   Program: %LOCALAPPDATA%\Programs\AURA      Data: %LOCALAPPDATA%\AURA  (never touched by install/uninstall)

!macro NSIS_HOOK_PREINSTALL
  ; Tauri's per-user default is %LOCALAPPDATA%\<productName>, which is AURA's DATA folder.
  ; Installing there would let an update or uninstall touch your data, so redirect it.
  ${If} $INSTDIR == "$LOCALAPPDATA\AURA"
    StrCpy $INSTDIR "$LOCALAPPDATA\Programs\AURA"
    ; Older builds installed the program into the data folder: remove only the program files there.
    Delete "$LOCALAPPDATA\AURA\AURA.exe"
    Delete "$LOCALAPPDATA\AURA\uninstall.exe"
    RMDir /r "$LOCALAPPDATA\AURA\backend"
  ${EndIf}
  CreateDirectory "$INSTDIR"
  SetOutPath "$INSTDIR"
  ; Start from a clean backend folder so files from an older version never linger.
  RMDir /r "$INSTDIR\backend"
!macroend
