# Use the upstream vendored tarball without the default TLS, plugin or SQLite features.
NU_MIN_VERSION = 0.108.0
NU_MIN_SITE = https://sources.buildroot.net/nushell
NU_MIN_SOURCE = nushell-$(NU_MIN_VERSION)-cargo6.tar.gz
NU_MIN_DL_SUBDIR = nushell
NU_MIN_LICENSE = MIT
NU_MIN_LICENSE_FILES = LICENSE
NU_MIN_DEPENDENCIES = host-rustc

define NU_MIN_BUILD_CMDS
	cd $(@D) && $(TARGET_MAKE_ENV) $(TARGET_CONFIGURE_OPTS) $(PKG_CARGO_ENV) \
		cargo build --locked --offline --release --no-default-features --bin nu -j$(PARALLEL_JOBS)
endef

define NU_MIN_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/target/$(RUSTC_TARGET_NAME)/release/nu $(TARGET_DIR)/usr/bin/nu
endef

$(eval $(generic-package))
