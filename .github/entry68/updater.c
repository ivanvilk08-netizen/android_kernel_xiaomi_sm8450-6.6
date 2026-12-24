// Marble recovery entry point. Needs no shell, dynamic loader or unzip in Recovery.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

extern const unsigned char _binary_busybox_start[], _binary_busybox_end[];
static char work[] = "/tmp/marble-install.XXXXXX";
static char bb[PATH_MAX];
static int ui_fd = -1;
static int log_fd = -1;

static void message(const char *fmt, ...) {
    char line[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(line, sizeof(line), fmt, ap);
    va_end(ap);
    dprintf(STDERR_FILENO, "%s\n", line);
    if (ui_fd >= 0)
        dprintf(ui_fd, "ui_print %s\nui_print\n", line);
}

static int run(char *const args[], int out) {
    pid_t pid = fork();
    if (pid < 0) return 1;
    if (pid == 0) {
        signal(SIGPIPE,SIG_DFL);
        if (out >= 0 && dup2(out, STDOUT_FILENO) < 0) _exit(126);
        execv(bb, args);
        dprintf(STDERR_FILENO, "BusyBox exec failed: %s\n", strerror(errno));
        _exit(126);
    }
    int status;
    while (waitpid(pid, &status, 0) < 0)
        if (errno != EINTR) return 1;
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    if (WIFSIGNALED(status)) message("Child terminated by signal %d", WTERMSIG(status));
    return 1;
}

static int write_tool(void) {
    int fd = open(bb, O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC, 0700);
    if (fd < 0) return -1;
    const unsigned char *p = _binary_busybox_start;
    size_t left = (size_t)(_binary_busybox_end - p);
    while (left) {
        ssize_t n = write(fd, p, left);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) { close(fd); return -1; }
        p += n;
        left -= (size_t)n;
    }
    return close(fd);
}

static int start(char *zip) {
    const char *entries[] = {"install.sh", "tools/marble-tool", "tools/lptools", "tools/zipstore"};
    struct stat st;
    if (stat(zip, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0 || access(zip,R_OK)) {
        message("ERROR: ZIP cannot be read. Copy it to unlocked internal storage.");
        return 1;
    }
    message("Opening ZIP (%lld bytes)", (long long)st.st_size);
    for (size_t i=0; i<sizeof(entries)/sizeof(*entries); ++i) {
        char dst[PATH_MAX];
        char *entry = (char *)entries[i];
        const char *base = strrchr(entry, '/');
        snprintf(dst, sizeof(dst), "%s/%s", work, base ? base+1 : entry);
        int fd = open(dst, O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC, 0700);
        if (fd < 0) { message("ERROR: Cannot create %s in /tmp: %s", entry,strerror(errno)); return 1; }
        int rc = run((char *const[]){bb,"unzip","-p",zip,entry,NULL},fd);
        int invalid = fstat(fd,&st) || st.st_size<=0;
        if (close(fd) || rc || invalid) {
            message("ERROR: Cannot extract %s (status %d). Check ZIP integrity and /tmp.",entry,rc);
            return 1;
        }
    }
    if (chdir(work)) { message("ERROR: Cannot enter installer directory"); return 1; }
    if (run((char *const[]){bb,"sha256sum","-c","-s","checksums",NULL},-1)) {
        message("ERROR: Startup file verification failed. Download the installer again.");
        return 1;
    }
    if (setenv("OUTFD","3",1) || setenv("ZIPFILE",zip,1) || setenv("WORK",work,1) ||
        setenv("PATH","/system/bin:/sbin:/vendor/bin:/bin",1)) {
        message("ERROR: Environment setup failed"); return 1;
    }
    char shell[PATH_MAX];
    snprintf(shell,sizeof(shell),"%s/bin/sh",work);
    if (setenv("MARBLE_SHELL",shell,1)) return 1;
    message("Startup files verified. Starting device checks.");
    return run((char *const[]){bb,"sh","./install.sh",NULL},-1);
}

int main(int argc, char **argv) {
    umask(077);
    if (argc < 4 || !*argv[2]) { message("ERROR: Missing Recovery installer arguments"); return 1; }
    char *end;
    long fd = strtol(argv[2], &end, 10);
    if (*end || fd < 3 || fd > INT_MAX || dup2((int)fd,3) < 0 || fcntl(3,F_SETFD,0) < 0) {
        message("ERROR: Recovery output descriptor unavailable"); return 1;
    }
    ui_fd=3;
    signal(SIGPIPE,SIG_IGN);
    if (dprintf(3,"ui_print Marble 6.6.165 / 68r1 - starting\nui_print\n") < 0) return 1;
    char log[]="/tmp/Marble68-XXXXXX.log";
    log_fd=mkstemps(log,4);
    if (log_fd>=0) {
        if (dup2(log_fd,2)<0) { message("ERROR: Cannot open log"); return 1; }
        fcntl(log_fd,F_SETFD,FD_CLOEXEC);
        message("Recovery log: %s",log);
    } else message("WARNING: Cannot create a log in /tmp");
    int rc=1;
    if (getuid()!=0 || geteuid()!=0) { message("ERROR: Recovery root is required"); goto finish; }
    if (argv[3][0]!='/') { message("ERROR: Recovery must provide an absolute ZIP path"); goto finish; }
    if (!mkdtemp(work)) { message("ERROR: Cannot create workspace in /tmp: %s",strerror(errno)); goto finish; }
    unsetenv("LD_PRELOAD");
    unsetenv("LD_LIBRARY_PATH");
    unsetenv("ENV");
    unsetenv("BASH_ENV");
    snprintf(bb,sizeof(bb),"%s/busybox",work);
    if (write_tool()) {
        message("ERROR: Cannot stage BusyBox in /tmp: %s",strerror(errno));
        unlink(bb); rmdir(work); goto finish;
    }
    char filename[PATH_MAX];
    snprintf(filename,sizeof(filename),"%s/checksums",work);
    FILE *checks=fopen(filename,"wx");
    if (checks) {
        int ok = fputs(
#include "checksums.h"
            ,checks)>=0;
        if (fclose(checks)==0 && ok) rc=start(argv[3]);
        else message("ERROR: Cannot write checksums");
    } else message("ERROR: Cannot create checksums");
    if (chdir("/") || run((char *const[]){bb,"rm","-rf","--",work,NULL},-1))
        message("WARNING: Temporary files remain at %s",work);
finish:
    message("Marble 68r1 installer exit %d",rc);
    if (log_fd>=0 && rc) {
        int dir=open("/data/media/0/Download",O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC|O_RDONLY);
        if (dir>=0) {
            const char *name=strrchr(log,'/')+1;
            int dst=openat(dir,name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
            if (dst>=0) {
                char buf[8192];
                off_t pos=0;
                ssize_t n;
                while ((n=pread(log_fd,buf,sizeof(buf),pos))>0 && write(dst,buf,n)==n) pos+=n;
                int ok=(n==0 && !fchmod(dst,0644) && !fsync(dst));
                if (!close(dst) && ok) message("Saved log: /sdcard/Download/%s",name);
                else { unlinkat(dir,name,0); message("Log remains in %s",log); }
            }
            close(dir);
        }
    }
    return rc;
}
