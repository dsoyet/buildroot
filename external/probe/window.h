#include <unistd.h>
#include <wayland-egl.h>
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include "xdg-shell.h"
#include "presentation-time.h"

static struct wl_display *display;
static struct wl_compositor *compositor;
static struct wl_surface *surface;
static struct xdg_wm_base *shell;
static struct wp_presentation *presentation;
static int configured, width=N, height=N;
static const char *mode;
#define REQUIRE(x) do { if (!(x)) { fprintf(stderr,"Failed: %s\n",#x); exit(1); } } while (0)

static void ping(void *d, struct xdg_wm_base *s, uint32_t serial) {
    xdg_wm_base_pong(s,serial);
}
static void configure(void *d, struct xdg_surface *s, uint32_t serial) {
    xdg_surface_ack_configure(s,serial);
    configured=1;
}
static void size(void *d, struct xdg_toplevel *t, int w, int h, struct wl_array *states) {
    if (w>0 && h>0) { width=w; height=h; }
}
static void closed(void *d, struct xdg_toplevel *t) {
    printf("CLOSED %s\n", mode);
    exit(0);
}
static void keymap(void *d, struct wl_keyboard *k, uint32_t f, int fd, uint32_t n) { close(fd); }
static void focus(void *d, struct wl_keyboard *k, uint32_t s, struct wl_surface *w, struct wl_array *keys) {
    printf("FOCUS %s\n",mode);
}
static void blur(void *d, struct wl_keyboard *k, uint32_t s, struct wl_surface *w) {}
static void key(void *d, struct wl_keyboard *k, uint32_t s,uint32_t t,uint32_t code,uint32_t state) {
    if (state) printf("KEY %s %u\n",mode,code);
}
static void mods(void *d,struct wl_keyboard *k,uint32_t s,uint32_t a,uint32_t b,uint32_t c,uint32_t g) {}
static void enter(void *d,struct wl_pointer *p,uint32_t s,struct wl_surface *w,wl_fixed_t x,wl_fixed_t y) {}
static void leave(void *d,struct wl_pointer *p,uint32_t s,struct wl_surface *w) {}
static void motion(void *d,struct wl_pointer *p,uint32_t t,wl_fixed_t x,wl_fixed_t y) {
    printf("MOTION %s %d %d\n",mode,wl_fixed_to_int(x),wl_fixed_to_int(y));
}
static void button(void *d,struct wl_pointer *p,uint32_t s,uint32_t t,uint32_t code,uint32_t state) {
    if (state) printf("BUTTON %s %u\n",mode,code);
}
static void axis(void *d,struct wl_pointer *p,uint32_t t,uint32_t a,wl_fixed_t v) {}
static void capabilities(void *d,struct wl_seat *seat,uint32_t caps) {
    static const struct wl_keyboard_listener keys={keymap,focus,blur,key,mods};
    static const struct wl_pointer_listener mouse={enter,leave,motion,button,axis};
    if (caps & WL_SEAT_CAPABILITY_KEYBOARD)
        wl_keyboard_add_listener(wl_seat_get_keyboard(seat),&keys,NULL);
    if (caps & WL_SEAT_CAPABILITY_POINTER)
        wl_pointer_add_listener(wl_seat_get_pointer(seat),&mouse,NULL);
}
static void clock_id(void *d,struct wp_presentation *p,uint32_t id) {}
static void global(void *d,struct wl_registry *r,uint32_t id,const char *name,uint32_t version) {
#define BIND(i) wl_registry_bind(r,id,&i##_interface,1)
    static const struct wl_seat_listener seat={capabilities};
    static const struct wp_presentation_listener clock={clock_id};
    if (!strcmp(name,"wl_compositor")) compositor=BIND(wl_compositor);
    if (!strcmp(name,"xdg_wm_base")) shell=BIND(xdg_wm_base);
    if (!strcmp(name,"wl_seat")) wl_seat_add_listener(BIND(wl_seat),&seat,NULL);
    if (!strcmp(name,"wp_presentation")) {
        presentation=BIND(wp_presentation);
        wp_presentation_add_listener(presentation,&clock,NULL);
    }
    REQUIRE(!strstr(name,"screencopy") && !strstr(name,"image_copy_capture") && !strstr(name,"x11_interop"));
}
static void removed(void *d,struct wl_registry *r,uint32_t id) {}
static void sync_output(void *d,struct wp_presentation_feedback *f,struct wl_output *o) {}
static void presented(void *d,struct wp_presentation_feedback *f,uint32_t hi,uint32_t lo,
                      uint32_t ns,uint32_t refresh,uint32_t sh,uint32_t sl,uint32_t flags) {
    printf("PRESENTED %s %ux%u seq=%u flags=%u\n",mode,width,height,sl,flags);
}
static void discarded(void *d,struct wp_presentation_feedback *f) {
    fprintf(stderr,"DISCARDED %s\n",mode);
    exit(1);
}
static void feedback(void) {
    static const struct wp_presentation_feedback_listener listener={sync_output,presented,discarded};
    wp_presentation_feedback_add_listener(wp_presentation_feedback(presentation,surface),&listener,NULL);
}
static void dispatch(void) {
    while (wl_display_dispatch(display)>=0) {}
    exit(1);
}
static void window(const char *title) {
    mode=title;
    setbuf(stdout,NULL);
    REQUIRE(getuid()!=0 && !getenv("DISPLAY"));
    display=wl_display_connect(NULL);
    REQUIRE(display);
    static const struct wl_registry_listener registry={global,removed};
    static const struct xdg_wm_base_listener wm={ping};
    static const struct xdg_surface_listener xdg={configure};
    static const struct xdg_toplevel_listener top={size,closed};
    wl_registry_add_listener(wl_display_get_registry(display),&registry,NULL);
    REQUIRE(wl_display_roundtrip(display)>=0 && compositor && shell && presentation);
    xdg_wm_base_add_listener(shell,&wm,NULL);
    surface=wl_compositor_create_surface(compositor);
    struct xdg_surface *role=xdg_wm_base_get_xdg_surface(shell,surface);
    xdg_surface_add_listener(role,&xdg,NULL);
    struct xdg_toplevel *t=xdg_surface_get_toplevel(role);
    xdg_toplevel_add_listener(t,&top,NULL);
    xdg_toplevel_set_title(t,title);
    xdg_toplevel_set_app_id(t,title);
    wl_surface_commit(surface);
    while (!configured) REQUIRE(wl_display_dispatch(display)>=0);
}
static void egl_window(void) {
    window("EGL");
    EGLDisplay egl=eglGetDisplay((EGLNativeDisplayType)display);
    REQUIRE(eglInitialize(egl,NULL,NULL));
    EGLConfig cfg;
    EGLint count;
    REQUIRE(eglChooseConfig(egl,(EGLint[]){EGL_SURFACE_TYPE,EGL_WINDOW_BIT,EGL_RENDERABLE_TYPE,
        EGL_OPENGL_ES2_BIT,EGL_RED_SIZE,8,EGL_NONE},&cfg,1,&count) && count);
    EGLContext ctx=eglCreateContext(egl,cfg,EGL_NO_CONTEXT,(EGLint[]){EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE});
    struct wl_egl_window *w=wl_egl_window_create(surface,width,height);
    EGLSurface win=eglCreateWindowSurface(egl,cfg,(EGLNativeWindowType)w,NULL);
    REQUIRE(eglMakeCurrent(egl,win,win,ctx));
    printf("EGL renderer %s\n",glGetString(GL_RENDERER));
    glClearColor(0,1,0,1);
    glClear(GL_COLOR_BUFFER_BIT);
    REQUIRE(glGetError()==GL_NO_ERROR);
    feedback();
    REQUIRE(eglSwapBuffers(egl,win));
    dispatch();
}
