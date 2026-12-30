# Stage the matching M51 interfaces separately from the cross SDK.
# Rebuilding the PAM package would also build Meson, Python and CMake.
M22_SYS = /storage/brhello/m51/staging/usr
define M22_STAGE_INTERFACES
	cp -a $(M22_SYS)/include/{crypt.h,security,openssl,wayland*.h,systemd} $(STAGING_DIR)/usr/include/
	cp -a $(M22_SYS)/lib/lib{crypt,pam,pam_misc,crypto,ffi,wayland-client,systemd}.so* \
		/storage/brhello/m51/host/lib/libzstd.a $(STAGING_DIR)/usr/lib/
	mkdir -p $(STAGING_DIR)/usr/share
	cp -a $(M22_SYS)/share/wayland-protocols $(STAGING_DIR)/usr/share/
endef
BUSYBOX_PRE_CONFIGURE_HOOKS += M22_STAGE_INTERFACES
PACKAGES_BUSYBOX_CONFIG_FIXUPS += $(call KCONFIG_ENABLE_OPT,CONFIG_PAM)$(sep)
