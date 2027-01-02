# Keep PAM for systemd, but not for BusyBox login.
define BUSYBOX_LINUX_PAM
	$(call KCONFIG_DISABLE_OPT,CONFIG_PAM)
endef
FLEX_CONF_OPTS := $(filter-out --disable-program,$(FLEX_CONF_OPTS)) --disable-bootstrap
BUSYBOX_PERMISSIONS := /bin/busybox f 0755 0 0 - - - - -
MESA3D_CONF_OPTS := $(filter-out -Dgles1=enabled -Dgallium-extra-hud=true,$(MESA3D_CONF_OPTS)) -Dgles1=disabled -Dgallium-extra-hud=false
SYSTEMD_CONF_OPTS += -Dxdg-autostart=false

ifeq ($(BR2_PACKAGE_INTEL_MEDIADRIVER),y)
INTEL_MEDIADRIVER_CONF_OPTS += -DBUILD_CMRTLIB=OFF -DENABLE_NONFREE_KERNELS=OFF
# Match the upstream iHD install directory and use only VA-DRM.
LIBVA_CONF_OPTS := $(filter-out -Ddriverdir=% -Dwith_wayland=%,$(LIBVA_CONF_OPTS)) -Ddriverdir=/usr/lib/dri -Dwith_wayland=no
LIBVA_DEPENDENCIES := $(filter-out wayland,$(LIBVA_DEPENDENCIES))

# Let FFmpeg dispatch SIMD at runtime above the generic x86-64 baseline.
FFMPEG_CONF_OPTS := $(filter-out --enable-avfilter --enable-avdevice --enable-network \
	--disable-sse% --disable-ssse3 --disable-avx% \
	--enable-hwaccels --enable-zlib --enable-openssl --enable-libdrm --enable-libxml2,$(FFMPEG_CONF_OPTS)) \
	--disable-shared --enable-static --disable-debug --disable-autodetect \
	--disable-avfilter --disable-avdevice --disable-network --disable-hwaccels \
	--enable-hwaccel=h264_vaapi,hevc_vaapi,vp9_vaapi,av1_vaapi
# The native development overlay imports only the staged static SDK.
FFMPEG_INSTALL_TARGET_CMDS =
FFMPEG_POST_INSTALL_TARGET_HOOKS =
endif

ifeq ($(BR2_PACKAGE_WPA_SUPPLICANT),y)
# Upstream enables introspection independently of the D-Bus backend.
WPA_SUPPLICANT_CONFIG_DISABLE += CONFIG_CTRL_IFACE_DBUS_INTRO CONFIG_P2P CONFIG_DPP CONFIG_OWE CONFIG_SAE_PK CONFIG_SUITEB CONFIG_TDLS
WPA_SUPPLICANT_CONFIG_ENABLE := $(filter-out CONFIG_P2P CONFIG_DPP CONFIG_OWE CONFIG_SAE_PK CONFIG_SUITEB%,$(WPA_SUPPLICANT_CONFIG_ENABLE))

# Skip the sample configuration, D-Bus policy, upstream units and preset.
define WPA_SUPPLICANT_INSTALL_TARGET_CMDS
	$(INSTALL) -Dm755 $(@D)/$(WPA_SUPPLICANT_SUBDIR)/wpa_supplicant $(TARGET_DIR)/usr/sbin/wpa_supplicant
endef
WPA_SUPPLICANT_INSTALL_INIT_SYSTEMD =
endif
