/* Report the fd capabilities queried by Dawn. Never included in the rootfs. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>

#define CHECK(call) do { VkResult r = (call); if (r) { \
    fprintf(stderr, "%s failed: %d\n", #call, r); exit(1); } } while (0)

static unsigned semaphore(VkPhysicalDevice dev, VkExternalSemaphoreHandleTypeFlagBits type) {
    VkPhysicalDeviceExternalSemaphoreInfo info = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_SEMAPHORE_INFO, .handleType = type
    };
    VkExternalSemaphoreProperties props = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_SEMAPHORE_PROPERTIES};
    vkGetPhysicalDeviceExternalSemaphoreProperties(dev, &info, &props);
    return props.externalSemaphoreFeatures;
}

int main(void) {
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_1};
    VkInstance instance;
    CHECK(vkCreateInstance(&(VkInstanceCreateInfo){
        .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app
    }, NULL, &instance));
    uint32_t count = 0;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, NULL));
    VkPhysicalDevice *devices = calloc(count, sizeof(*devices));
    if (!count || !devices) return 1;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, devices));
    for (uint32_t i = 0; i < count; i++) {
        VkPhysicalDevice dev = devices[i];
        VkPhysicalDeviceProperties props;
        vkGetPhysicalDeviceProperties(dev, &props);
        uint32_t n = 0;
        CHECK(vkEnumerateDeviceExtensionProperties(dev, NULL, &n, NULL));
        VkExtensionProperties *extensions = calloc(n, sizeof(*extensions));
        if (!extensions) return 1;
        CHECK(vkEnumerateDeviceExtensionProperties(dev, NULL, &n, extensions));
        int memory = 0, sem = 0, dmabuf = 0, modifiers = 0;
        for (uint32_t j = 0; j < n; j++) {
            const char *name = extensions[j].extensionName;
            memory |= !strcmp(name, "VK_KHR_external_memory_fd");
            sem |= !strcmp(name, "VK_KHR_external_semaphore_fd");
            dmabuf |= !strcmp(name, "VK_EXT_external_memory_dma_buf");
            modifiers |= !strcmp(name, "VK_EXT_image_drm_format_modifier");
        }
        free(extensions);
        /* Semaphore feature bits: 1 = exportable, 2 = importable. */
        printf("INTEROP {\"index\":%u,\"vendor\":%u,\"device\":%u,\"memoryFd\":%d,"
               "\"dmaBuf\":%d,\"modifiers\":%d,\"semaphoreFd\":%d,\"opaqueFd\":%u,\"syncFd\":%u}\n",
               i, props.vendorID, props.deviceID, memory, dmabuf, modifiers, sem,
               semaphore(dev, VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_OPAQUE_FD_BIT),
               semaphore(dev, VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_SYNC_FD_BIT));
    }
    free(devices);
    vkDestroyInstance(instance, NULL);
    return 0;
}
