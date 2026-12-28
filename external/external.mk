include $(BR2_EXTERNAL_BRHELLO_PATH)/package/hello/hello.mk
include $(BR2_EXTERNAL_BRHELLO_PATH)/package/nu-min/nu-min.mk

ifeq ($(BR2_PACKAGE_NU_MIN),y)
SYSTEMD_CONF_OPTS += -Dxdg-autostart=false
endif

ifeq ($(BR2_PACKAGE_MESA3D_GALLIUM_DRIVER_VIRGL),y)
MESA3D_CONF_OPTS := $(filter-out -Dgles1=enabled -Dgallium-extra-hud=true,$(MESA3D_CONF_OPTS)) -Dgles1=disabled -Dgallium-extra-hud=false
endif

# Serial getty already runs login as root. No desktop applet needs setuid.
BUSYBOX_PERMISSIONS := /bin/busybox f 0755 0 0 - - - - -
