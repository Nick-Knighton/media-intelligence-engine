from hashlib import file_digest


def sha256(handle):
    return file_digest(handle, "sha256").hexdigest()
