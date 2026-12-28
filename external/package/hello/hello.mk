HELLO_VERSION = 1
HELLO_SITE = $(BR2_EXTERNAL_BRHELLO_PATH)/package/hello/src
HELLO_SITE_METHOD = local

define HELLO_BUILD_CMDS
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_LDFLAGS) -o $(@D)/hello $(@D)/hello.c
endef

define HELLO_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/hello $(TARGET_DIR)/usr/bin/hello
endef

$(eval $(generic-package))
