"""Windows only. Inspect access masks without trying to modify source files."""
import ctypes as c
import msvcrt
import os
import stat
from ctypes.wintypes import DWORD, HANDLE

adv = c.WinDLL("advapi32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)
kernel.CreateFileW.restype = HANDLE


def check(ok):
    if not ok:
        raise c.WinError(c.get_last_error())


def create_worker_output(parent,leaf):
    """Create only new database and preview directories with an inheritable low label."""
    if leaf not in ("database","thumbnails"):
        raise ValueError("Unexpected worker output directory")
    target=local(parent)/leaf

    class Attributes(c.Structure):
        _fields_=[("size",DWORD),("descriptor",HANDLE),("inherit",DWORD)]

    descriptor=HANDLE()
    check(adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        "S:(ML;OICI;NW;;;LW)",1,c.byref(descriptor),None))
    try:
        attrs=Attributes(c.sizeof(Attributes),descriptor,0)
        check(kernel.CreateDirectoryW(str(target),c.byref(attrs)))
    finally:
        kernel.LocalFree(descriptor)


def permissions(path):
    # OWNER | GROUP | DACL | mandatory integrity label. AccessCheck needs an impersonation token.
    descriptor, token, duplicate = HANDLE(), HANDLE(), HANDLE()
    err = adv.GetNamedSecurityInfoW(str(path), 1, 0x17, None, None, None, None, c.byref(descriptor))
    if err:
        raise c.WinError(err)
    try:
        check(adv.OpenProcessToken(HANDLE(-1), 10, c.byref(token)))
        check(adv.DuplicateToken(token, 2, c.byref(duplicate)))
        mapping = (DWORD * 4)(0x120089, 0x120116, 0x1200A0, 0x1F01FF)
        privileges = c.create_string_buffer(4096)
        size, mask, allowed = DWORD(4096), DWORD(), DWORD()
        check(adv.AccessCheck(descriptor, duplicate, 0x02000000, mapping, privileges,
                              c.byref(size), c.byref(mask), c.byref(allowed)))
        if not allowed.value:
            raise PermissionError(str(path))
        return mask.value
    finally:
        kernel.LocalFree(descriptor)
        for handle in (duplicate, token):
            if handle:
                kernel.CloseHandle(handle)


def require_readonly(path):
    # WRITE_DATA, APPEND_DATA, WRITE_EA, DELETE_CHILD, WRITE_ATTRIBUTES,
    # DELETE, WRITE_DAC and WRITE_OWNER. Parent DELETE_CHILD can bypass DELETE.
    if permissions(path) & 0xD0156 or permissions(path.parent) & 0x40:
        raise PermissionError(f"Unsafe write/delete rights on {path} or its parent")


def linked(path):
    return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def local(path):
    if not path.is_absolute() or len(path.drive) != 2 or ".." in path.parts or ":" in str(path)[2:]:
        raise ValueError("Use an absolute local drive path")
    if kernel.GetDriveTypeW(path.anchor) not in (2, 3):
        raise ValueError("Local storage required")
    fs = c.create_unicode_buffer(64)
    check(kernel.GetVolumeInformationW(path.anchor, None, 0, None, None, None, fs, len(fs)))
    if fs.value != "NTFS":
        raise ValueError("V1 requires NTFS")
    for p in (*reversed(path.parents), path):
        if linked(p):
            raise ValueError(f"Reparse point rejected: {p}")
    return path.resolve(strict=True)


def validate(source, workspace):
    source, workspace = local(source), local(workspace)
    if not source.is_dir() or not workspace.is_dir():
        raise ValueError("Expected existing directories")
    if source.is_relative_to(workspace) or workspace.is_relative_to(source):
        raise ValueError("Overlapping paths")
    require_readonly(source)
    return source, workspace


def open_media(path):
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING
    raw = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0, None)
    check(raw != HANDLE(-1).value)
    return os.fdopen(msvcrt.open_osfhandle(raw, os.O_RDONLY | os.O_BINARY), "rb")
