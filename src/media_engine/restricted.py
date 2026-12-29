"""Run a fixed media command in a low-integrity Windows child process."""
import ctypes as c, sys, os
from ctypes.wintypes import HANDLE,DWORD
from pathlib import Path
from subprocess import list2cmdline
adv=c.WinDLL('advapi32',use_last_error=True)
k=c.WinDLL('kernel32',use_last_error=True)
def check(v):
    if not v: raise c.WinError(c.get_last_error())
class Sid(c.Structure):
    _fields_=[('sid',HANDLE),('attr',DWORD)]
class Info(c.Structure):
    _fields_=[('proc',HANDLE),('thread',HANDLE),('id',DWORD),('tid',DWORD)]
import tomllib
cfg = tomllib.loads(Path("config.toml").read_text(encoding="utf-8-sig"))
from . import management
work = management.folder()
source = Path(management.roots()[int(os.getenv("MIE_SOURCE","0"))])
if os.getenv("MIE_JOB") and source!=Path(os.environ["MIE_ROOT"]):
    raise ValueError("Folder registration changed during processing")
if sys.argv[1:] not in (["scan"], ["preview"], ["sample"], ["scenes"], ["quality"], ["speech"], ["follow"]) or c.sizeof(HANDLE) != 8:
    raise SystemExit("Expected a fixed refresh step and 64-bit Python")
orig,limited=HANDLE(),HANDLE()
check(adv.OpenProcessToken(HANDLE(-1),0xB,c.byref(orig)))
check(adv.CreateRestrictedToken(orig,1,0,None,0,None,0,None,c.byref(limited)))
new=HANDLE()
check(adv.DuplicateTokenEx(limited,0x2000000,None,2,1,c.byref(new)))
limited=new
label=Sid()
check(adv.ConvertStringSidToSidW("S-1-16-4096",c.byref(label)))
label.attr=32
check(adv.SetTokenInformation(limited,25,c.byref(label),c.sizeof(label)+12))
si=c.create_string_buffer(104)
si[0]=104

import msvcrt
reader, writer = os.pipe()
h=msvcrt.get_osfhandle(writer)
os.set_handle_inheritable(h,True)
DWORD.from_buffer(si,60).value=256
HANDLE.from_buffer(si,88).value=h
HANDLE.from_buffer(si,96).value=h
pi=Info()
os.environ['PYTHONPATH']=str(Path('src').resolve())
os.environ['TEMP']=os.environ['TMP']=str(work)
interpreter=str(Path(".venv/Scripts/python.exe").resolve())
args = [interpreter, "-B", "-u", "-m", "media_engine", sys.argv[1], str(source)]
if sys.argv[1]=="scan":
    args.append("--previews")
cmd=c.create_unicode_buffer(list2cmdline(args))
check(adv.CreateProcessAsUserW(limited,interpreter,cmd,None,None,True,0x8000000,None,str(Path.cwd()),si,c.byref(pi)))
os.close(writer)
with os.fdopen(reader,'rb') as output:
    for line in output:
        sys.stdout.buffer.write(line)
        sys.stdout.buffer.flush()
k.WaitForSingleObject(pi.proc,-1)
rc=DWORD()
check(k.GetExitCodeProcess(pi.proc,c.byref(rc)))
sys.exit(rc.value)
