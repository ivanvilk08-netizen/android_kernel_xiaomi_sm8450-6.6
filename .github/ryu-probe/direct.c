/* SPDX-License-Identifier: GPL-2.0+ OR Apache-2.0
 * Marble EU build only: byte-compare against a separately mounted, read-only
 * EROFS source. Changed, missing and small files keep the normal disk buffer.
 */
#include <fcntl.h>
#include <linux/openat2.h>
#include <sys/syscall.h>
#include <sys/statvfs.h>
static int marble_base(struct erofs_inode *inode, char **name)
{
    const char *root = getenv("MARBLE_EROFS_RO");
    const char *path = inode->i_srcpath;
    int dir, fd;
    struct stat s;
    struct statvfs v;
    struct open_how how = { .flags = O_RDONLY | O_CLOEXEC | O_NONBLOCK,
        .resolve = RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS | RESOLVE_NO_XDEV };
    if (!root || root[0] != '/' || !path || inode->i_size < 4096 ||
        !S_ISREG(inode->i_mode)) return -1;
    while (*path == '/') ++path;
    dir = open(root, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (dir < 0) return -1;
    fd = syscall(SYS_openat2, dir, path, &how, sizeof(how));
    close(dir);
    if (fd < 0) return -1;
    if (fstat(fd, &s) || !S_ISREG(s.st_mode) || s.st_size != inode->i_size ||
        fstatvfs(fd, &v) || !(v.f_flag & ST_RDONLY) ||
        asprintf(name, "%s/%s", root, path) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static int marble_read_data(struct erofs_inode *inode, struct erofs_tarfile *tar)
{
    char *path = NULL;
    int base = marble_base(inode, &path);
    int dst = -1, ret = -EIO;
    u64 off = 0, pos = 0;
    unsigned char check[65536];
    if (base < 0) return tarerofs_write_file_data(inode, tar);
    while (pos < inode->i_size) {
        void *buf;
        u64 left = inode->i_size - pos;
        int n = erofs_iostream_read(&tar->ios, &buf,
                        left < sizeof(check) ? left : sizeof(check));
        if (n <= 0 || n > sizeof(check)) goto done;
        if (dst < 0) {
            if (pread(base, check, n, pos) != n) goto done;
            if (!memcmp(buf, check, n)) {
                pos += n;
                continue;
            }
            inode->i_diskbuf = calloc(1, sizeof(*inode->i_diskbuf));
            if (!inode->i_diskbuf) goto done;
            dst = erofs_diskbuf_reserve(inode->i_diskbuf, 0, &off);
            if (dst < 0) goto done;
            for (u64 k = 0; k < pos;) {
                size_t len = pos-k < sizeof(check) ? pos-k : sizeof(check);
                if (pread(base, check, len, k) != len ||
                    pwrite(dst, check, len, off+k) != len) goto done;
                k += len;
            }
        }
        if (pwrite(dst, buf, n, off+pos) != n) goto done;
        pos += n;
    }
    if (dst < 0) {
        free(inode->i_srcpath);
        inode->i_srcpath = path;
        path = NULL;
        inode->datasource = EROFS_INODE_DATA_SOURCE_LOCALPATH;
    } else {
        erofs_diskbuf_commit(inode->i_diskbuf, inode->i_size);
        inode->datasource = EROFS_INODE_DATA_SOURCE_DISKBUF;
    }
    ret = 0;
done:
    free(path);
    close(base);
    return ret;
}
