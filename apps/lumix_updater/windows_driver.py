"""User-invoked driver guide and separate elevated Zadig launcher.

The updater itself stays unelevated. No driver is downloaded or installed in
the background. The owner selects the camera and confirms Install in Zadig.
"""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ZADIG_URL='https://zadig.akeo.ie/'
ZADIG_GUIDE='https://github.com/pbatard/libwdi/wiki/Zadig'
ZADIG_29_SHA256='4ecaa95df3da3621486a043aef8b3050b8bafe7c901402871e816229ef82039b'
INSTRUCTIONS=(
    '1. Connect one awake GM1, GM1S, GM5, GX9 or GX7MK3 in service mode.\n\n'
    '2. Click Install WinUSB in the updater and allow the separate helper through Windows UAC. '
    'It selects the connected camera automatically. The updater stays unelevated.\n\n'
    'Manual alternative if automatic installation fails:\n\n'
    '2. Download Zadig from the official site below. Choose Open downloaded Zadig to launch it separately. '
    'Only Zadig requests administrator access; keep this updater running normally.\n\n'
    '3. In Zadig, choose Options → List All Devices. Select the camera service entry '
    '(DMC-GM1, DMC-GM1S, DMC-GM5, DC-GX9 or DC-GX7MK3) and confirm USB ID 04DA:2370.\n\n'
    '4. Choose WinUSB as the replacement driver, then click Install Driver or Replace Driver. '
    'Use only the matching camera service entry.\n\n'
    '5. When installation finishes, close Zadig, reconnect the awake camera in service mode, '
    'and click Read camera here. A completed backup can be reused.\n\n'
    'Already shows WinUSB in Zadig? Close other camera programs and reconnect before retrying.'
)


def install_winusb(progress=lambda *_:None):
    """Install through a separate elevated PowerShell process, then check its result."""
    if sys.platform!='win32':raise ValueError('WinUSB installation is only available on Windows')
    directory=Path(__file__).parent/'driver'
    names=('install-winusb.ps1','lumix_gm_winusb.inf')
    if not all((directory/name).is_file() for name in names):
        raise ValueError('The driver helper is missing. Extract the entire updated Windows package.')
    powershell=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'

    class ExecuteInfo(ctypes.Structure):
        _fields_=[('size',ctypes.c_ulong),('mask',ctypes.c_ulong),('window',ctypes.c_void_p),
            ('verb',ctypes.c_wchar_p),('file',ctypes.c_wchar_p),('parameters',ctypes.c_wchar_p),
            ('directory',ctypes.c_wchar_p),('show',ctypes.c_int),('instance',ctypes.c_void_p),
            ('id_list',ctypes.c_void_p),('class_name',ctypes.c_wchar_p),('class_key',ctypes.c_void_p),
            ('hot_key',ctypes.c_ulong),('icon',ctypes.c_void_p),('process',ctypes.c_void_p)]

    with tempfile.TemporaryDirectory(prefix='Lumix-WinUSB-helper-') as folder:
        root=Path(folder)
        for name in names:shutil.copyfile(directory/name,root/name)
        result_path=root/'result.json'
        parameters=subprocess.list2cmdline(['-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass',
            '-File',str(root/names[0]),'-ResultPath',str(result_path)])
        info=ExecuteInfo();info.size=ctypes.sizeof(info);info.mask=0x40|0x100
        info.verb='runas';info.file=str(powershell);info.parameters=parameters
        info.directory=str(root);info.show=0
        shell=ctypes.WinDLL('shell32',use_last_error=True)
        launch=shell.ShellExecuteExW;launch.argtypes=[ctypes.POINTER(ExecuteInfo)];launch.restype=ctypes.c_int
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        wait=kernel.WaitForSingleObject;wait.argtypes=[ctypes.c_void_p,ctypes.c_ulong];wait.restype=ctypes.c_ulong
        close=kernel.CloseHandle;close.argtypes=[ctypes.c_void_p];close.restype=ctypes.c_int
        progress('Allow Windows administrator access for the separate USB driver helper',0,1)
        if not launch(ctypes.byref(info)):
            code=ctypes.get_last_error()
            if code==1223:raise ValueError('WinUSB installation cancelled at the Windows administrator prompt.')
            raise OSError(code,'Windows could not start the USB driver helper')
        if not info.process:raise OSError('Windows did not return the driver helper process')
        try:
            progress('Installing WinUSB for the connected GM camera…',0,1)
            if wait(info.process,0xffffffff)!=0:raise OSError('Windows could not wait for the driver helper')
        finally:close(info.process)
        if not result_path.is_file():raise ValueError('The driver helper stopped without a result. See USB driver setup for the manual alternative.')
        result=json.loads(result_path.read_text(encoding='utf-8-sig'))
        if not isinstance(result,dict) or type(result.get('ok')) is not bool or not isinstance(result.get('message'),str):
            raise ValueError('The driver helper returned an invalid result')
        if not result['ok']:
            raise ValueError(result['message']+'\n\nStep: '+str(result.get('step','unknown'))+
                '\n'+str(result.get('output',''))[-2000:])
        progress('WinUSB is installed',1,1)
        return result


def open_zadig(path):
    if sys.platform!='win32':raise ValueError('WinUSB setup is only needed on Windows')
    path=Path(path).expanduser().resolve()
    if not path.is_file() or path.suffix.lower()!='.exe':raise ValueError('Choose the downloaded Zadig executable')
    if path.stat().st_size!=5334088 or hashlib.sha256(path.read_bytes()).hexdigest()!=ZADIG_29_SHA256:
        raise ValueError('This launcher recognizes the official Zadig 2.9 download only. '
            'Download it from the official site, or follow the manual steps for another version.')
    shell=ctypes.WinDLL('shell32',use_last_error=True)
    launch=shell.ShellExecuteW
    launch.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_int]
    launch.restype=ctypes.c_ssize_t
    status=launch(None,'runas',str(path),None,str(path.parent),1)
    if status<=32:
        raise OSError('Windows did not start Zadig. Administrator approval may have been cancelled. '
            'The updater has not installed or changed a driver.')
    return dict(separate_installer_started=True,main_app_elevated=False,driver_installation_confirmed=False)
