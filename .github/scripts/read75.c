// SPDX-License-Identifier: GPL-2.0-or-later
// Stream the complete inventory of an installer-generated EROFS to Python.
// Never extract files or follow links. Only the freshly staged DLKM is input.
#include <stdlib.h>
#include <unistd.h>
#include <sys/stat.h>
#include "erofs/print.h"
#include "erofs/dir.h"
#include "erofs/xattr.h"

static unsigned depth, count;
static unsigned long long bytes;
static char path[4096], keys[65536], value[65536];
static int visit(erofs_nid_t parent, erofs_nid_t nid);
static int descend(struct erofs_dir_context *ctx)
{
    if (ctx->dot_dotdot) return 0;
    size_t saved = strlen(path), n = saved;
    if (n + 1 + ctx->de_namelen >= sizeof(path) ||
        memchr(ctx->dname, '/', ctx->de_namelen) ||
        memchr(ctx->dname, 0, ctx->de_namelen)) return -EINVAL;
    if (n) path[n++]='/';
    memcpy(path+n,ctx->dname,ctx->de_namelen);
    path[n+ctx->de_namelen]=0;
    int ret=visit(ctx->dir->nid,ctx->de_nid);
    path[saved]=0;
    return ret;
}
static void emit(const char *p, size_t n)
{
    if (fwrite(p,1,n,stdout)!=n) exit(3);
}
static int visit(erofs_nid_t parent, erofs_nid_t nid)
{
    struct erofs_inode i = { .sbi=&g_sbi, .nid=nid };
    if (++depth>48 || ++count>10000 || erofs_read_inode_from_disk(&i)) return -EIO;
    int dir=S_ISDIR(i.i_mode);
    if (!dir && !S_ISREG(i.i_mode) && !S_ISLNK(i.i_mode)) return -EINVAL;
    if (i.i_size>128ULL<<20 || (bytes+=i.i_size)>256ULL<<20) return -EFBIG;
    int len=erofs_listxattr(&i,keys,sizeof(keys));
    if (len<0 || len>(int)sizeof(keys)) return -EIO;
    const char *name=*path ? path : ".";
    printf("%zu %u %u %u %u %llu %u %llu\n",strlen(name),(unsigned)i.i_mode,
        i.i_uid,i.i_gid,i.i_nlink,(unsigned long long)i.i_mtime,i.i_mtime_nsec,
        dir?0ULL:(unsigned long long)i.i_size);
    emit(name,strlen(name));
    for (int p=0; p<len;) {
        size_t k=strnlen(keys+p,len-p);
        if (!k || k>=len-p) return -EIO;
        int n=erofs_getxattr(&i,keys+p,value,sizeof(value));
        if (n<0 || n>(int)sizeof(value)) return -EIO;
        printf("%zu %d\n",k,n);
        emit(keys+p,k); emit(value,n);
        p+=k+1;
    }
    puts("0 0");
    if (dir) {
        struct erofs_dir_context c={.flags=EROFS_READDIR_VALID_PNID,.pnid=parent,
            .dir=&i,.cb=descend};
        if (erofs_iterate_dir(&c,true)) return -EIO;
    } else if (i.i_size) {
        char *data=malloc(i.i_size);
        if (!data || erofs_pread(&i,data,i.i_size,0)) return -EIO;
        emit(data,i.i_size);
        free(data);
    }
    --depth;
    return 0;
}
int main(int argc,char **argv)
{
    struct stat st;
    if (argc!=2 || lstat(argv[1],&st) || !S_ISREG(st.st_mode)) return 1;
    erofs_init_configure();
    if (erofs_dev_open(&g_sbi,argv[1],O_RDONLY) || erofs_read_superblock(&g_sbi) ||
        visit(g_sbi.root_nid,g_sbi.root_nid)) return 2;
    erofs_put_super(&g_sbi);
    erofs_dev_close(&g_sbi);
    return fflush(stdout)!=0;
}
