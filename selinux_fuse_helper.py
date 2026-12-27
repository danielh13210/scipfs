import ctypes
import os
import stat

# Load libc with errno tracking enabled
libc = ctypes.CDLL("libc.so.6", use_errno=True)

# int mount(const char *source, const char *target,
#           const char *filesystemtype, unsigned long mountflags,
#           const void *data);
libc.mount.argtypes = [
    ctypes.c_char_p,
    ctypes.c_char_p,
    ctypes.c_char_p,
    ctypes.c_ulong,
    ctypes.c_char_p,
]
libc.mount.restype = ctypes.c_int

# Standard mount flags from <sys/mount.h>
MS_NOSUID = 2
MS_NODEV = 4

def mount_fuse(source: str, mountpoint: str, subtype: str, selinux_context: str = None) -> int:
    # Open /dev/fuse (returns FD; keep it open for your FUSE daemon loop)
    fuse_fd = os.open("/dev/fuse", os.O_RDWR)

    # rootmode=40000 is octal for S_IFDIR (0o040000)
    opts = [
        f"fd={fuse_fd}",
        f"rootmode={stat.S_IFDIR:o}",
        "user_id=0",
        "group_id=0",
        "allow_other",
    ]
    if selinux_context:
        opts.append(f"context={selinux_context}")

    data = ",".join(opts).encode("utf-8")
    fstype = f"fuse.{subtype}".encode("utf-8")
    flags = MS_NOSUID | MS_NODEV

    ret = libc.mount(
        source.encode("utf-8"),
        mountpoint.encode("utf-8"),
        fstype,
        flags,
        data,
    )

    if ret != 0:
        err = ctypes.get_errno()
        os.close(fuse_fd)
        raise OSError(err, os.strerror(err))

    return fuse_fd
