// Transient diagnostic, never installed. Use the same DRM backend as Chromium.
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <va/va.h>
#include <va/va_drm.h>
#include <va/va_str.h>

static void check(VAStatus status)
{
    if (status != VA_STATUS_SUCCESS) {
        fprintf(stderr, "VA-API failed: %s\n", vaErrorStr(status));
        exit(1);
    }
}

int main(void)
{
    int fd = open("/dev/dri/renderD128", O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        perror("renderD128");
        return 1;
    }
    VADisplay display = vaGetDisplayDRM(fd);
    if (!display)
        return 1;
    int major, minor, count;
    check(vaInitialize(display, &major, &minor));
    printf("VA-API %d.%d %s\n", major, minor, vaQueryVendorString(display));
    VAProfile profiles[vaMaxNumProfiles(display)];
    VAEntrypoint entries[vaMaxNumEntrypoints(display)];
    check(vaQueryConfigProfiles(display, profiles, &count));
    for (int i = 0; i < count; i++) {
        int n;
        check(vaQueryConfigEntrypoints(display, profiles[i], entries, &n));
        for (int j = 0; j < n; j++)
            printf("%s %s\n", vaProfileStr(profiles[i]), vaEntrypointStr(entries[j]));
    }
    check(vaTerminate(display));
    close(fd);
    return 0;
}
