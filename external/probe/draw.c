#ifdef WSI
#ifdef _WIN32
#define VK_USE_PLATFORM_WIN32_KHR
#else
#define VK_USE_PLATFORM_WAYLAND_KHR
#endif
#endif
#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vert.h"
#include "frag.h"

#define CHECK(call) do { VkResult r = (call); if (r) { \
    fprintf(stderr, "%s failed: %d\n", #call, r); exit(1); } } while (0)
#define INFO(type) .sType = VK_STRUCTURE_TYPE_##type
enum { N = 512 };
static VkDevice device;
static VkPhysicalDeviceMemoryProperties mem;

static VkDeviceMemory allocate(VkMemoryRequirements req, uint32_t flags) {
    for (unsigned i = 0; i < mem.memoryTypeCount; i++) {
        if (!(req.memoryTypeBits & (1u << i)) ||
            (mem.memoryTypes[i].propertyFlags & flags) != flags) continue;
        VkDeviceMemory result;
        CHECK(vkAllocateMemory(device, &(VkMemoryAllocateInfo){
            INFO(MEMORY_ALLOCATE_INFO), .allocationSize=req.size, .memoryTypeIndex=i
        }, NULL, &result));
        return result;
    }
    fprintf(stderr, "No compatible memory\n");
    exit(1);
}

static VkPipelineShaderStageCreateInfo shader(const uint32_t *code, size_t size,
                                              VkShaderStageFlagBits stage) {
    VkShaderModule module;
    CHECK(vkCreateShaderModule(device, &(VkShaderModuleCreateInfo){
        INFO(SHADER_MODULE_CREATE_INFO), .codeSize=size, .pCode=code
    }, NULL, &module));
    return (VkPipelineShaderStageCreateInfo){INFO(PIPELINE_SHADER_STAGE_CREATE_INFO),
        .module=module, .stage=stage, .pName="main"};
}

#ifdef WSI
#ifdef _WIN32
#define REQUIRE(x) do { if (!(x)) { fprintf(stderr, "Failed: %s\n", #x); return 1; } } while (0)
#define PLATFORM_SURFACE VK_KHR_WIN32_SURFACE_EXTENSION_NAME
#else
#define PLATFORM_SURFACE VK_KHR_WAYLAND_SURFACE_EXTENSION_NAME
#include "window.h"
#endif
#endif
int main(int argc, char **argv) {
#ifdef WSI
#ifdef _WIN32
    setbuf(stdout,NULL);
    HINSTANCE module=GetModuleHandle(NULL);
    WNDCLASSA wc={.lpfnWndProc=DefWindowProcA, .hInstance=module, .lpszClassName="VenusProbe"};
    REQUIRE(RegisterClassA(&wc));
    int width=480, height=400;
    HWND hwnd=CreateWindowExA(WS_EX_TOPMOST,wc.lpszClassName,"Vulkan",WS_POPUP|WS_VISIBLE,
                              32,32,width,height,NULL,NULL,module,NULL);
    REQUIRE(hwnd);
#else
    if (argc==2 && !strcmp(argv[1],"egl")) egl_window();
    window("Vulkan");
#endif
#endif
    VkInstance instance;
    CHECK(vkCreateInstance(&(VkInstanceCreateInfo){INFO(INSTANCE_CREATE_INFO),
        #ifdef WSI
        .enabledExtensionCount=2, .ppEnabledExtensionNames=(const char*[]){
            VK_KHR_SURFACE_EXTENSION_NAME,PLATFORM_SURFACE},
#endif
        .pApplicationInfo=&(VkApplicationInfo){INFO(APPLICATION_INFO), .apiVersion=VK_API_VERSION_1_3}
    }, NULL, &instance));
    uint32_t count=0;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, NULL));
    if (!count) return 1;
    VkPhysicalDevice *devices=calloc(count,sizeof *devices);
    if (!devices) return 1;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, devices));
    for (unsigned i=0; i<count; ++i) {
        VkPhysicalDeviceProperties p;
        vkGetPhysicalDeviceProperties(devices[i],&p);
        printf("device[%u] %04x:%04x %s\n",i,p.vendorID,p.deviceID,p.deviceName);
    }
    if (argc==2 && !strcmp(argv[1],"--list")) return 0;
    const char *index=argc==2 ? argv[1] : "0";
    if (argc>2 || !*index || index[strspn(index,"0123456789")] ||
        strtoul(index,NULL,10)>=count) {
        fprintf(stderr,"Usage: draw [--list|DEVICE_INDEX]\n");
        return 2;
    }
    VkPhysicalDevice gpu=devices[strtoul(index,NULL,10)];
    free(devices);
    VkPhysicalDeviceDriverProperties driver={INFO(PHYSICAL_DEVICE_DRIVER_PROPERTIES)};
    VkPhysicalDeviceProperties2 props={INFO(PHYSICAL_DEVICE_PROPERTIES_2), .pNext=&driver};
    vkGetPhysicalDeviceProperties2(gpu, &props);
    printf("GPU %s driver %s %s\n", props.properties.deviceName, driver.driverName, driver.driverInfo);
    if (driver.driverID != VK_DRIVER_ID_MESA_VENUS || props.properties.apiVersion < VK_API_VERSION_1_3)
        return 1;
    vkGetPhysicalDeviceMemoryProperties(gpu, &mem);
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, NULL);
    VkQueueFamilyProperties families[count];
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, families);
    unsigned q=0;
    while (q<count && !(families[q].queueFlags & VK_QUEUE_GRAPHICS_BIT)) q++;
    if (q==count) return 1;
#ifdef WSI
    VkSurfaceKHR ws;
#ifdef _WIN32
    CHECK(vkCreateWin32SurfaceKHR(instance,&(VkWin32SurfaceCreateInfoKHR){
        INFO(WIN32_SURFACE_CREATE_INFO_KHR),.hinstance=module,.hwnd=hwnd},NULL,&ws));
#else
    CHECK(vkCreateWaylandSurfaceKHR(instance,&(VkWaylandSurfaceCreateInfoKHR){
        INFO(WAYLAND_SURFACE_CREATE_INFO_KHR),.display=display,.surface=surface},NULL,&ws));
#endif
    VkBool32 supported;
    CHECK(vkGetPhysicalDeviceSurfaceSupportKHR(gpu,q,ws,&supported));
    REQUIRE(supported);
#endif
    CHECK(vkCreateDevice(gpu, &(VkDeviceCreateInfo){INFO(DEVICE_CREATE_INFO),
#ifdef WSI
        .enabledExtensionCount=1,.ppEnabledExtensionNames=(const char*[]){VK_KHR_SWAPCHAIN_EXTENSION_NAME},
#endif
        .pNext=&(VkPhysicalDeviceDynamicRenderingFeatures){INFO(PHYSICAL_DEVICE_DYNAMIC_RENDERING_FEATURES),
            .dynamicRendering=VK_TRUE},
        .queueCreateInfoCount=1, .pQueueCreateInfos=&(VkDeviceQueueCreateInfo){
            INFO(DEVICE_QUEUE_CREATE_INFO), .queueFamilyIndex=q, .queueCount=1, .pQueuePriorities=&(float){1}}
    }, NULL, &device));
    VkQueue queue;
    vkGetDeviceQueue(device,q,0,&queue);
    VkFormat format=VK_FORMAT_R8G8B8A8_UNORM;
    VkImage image;
    VkExtent3D extent={N,N,1};
    CHECK(vkCreateImage(device, &(VkImageCreateInfo){INFO(IMAGE_CREATE_INFO),
        .imageType=VK_IMAGE_TYPE_2D, .format=format, .extent=extent, .mipLevels=1, .arrayLayers=1,
        .samples=VK_SAMPLE_COUNT_1_BIT, .usage=VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT
    }, NULL, &image));
    VkMemoryRequirements req;
    vkGetImageMemoryRequirements(device,image,&req);
    CHECK(vkBindImageMemory(device,image,allocate(req,0),0));
    VkImageSubresourceRange range={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};
    VkImageView view;
    CHECK(vkCreateImageView(device,&(VkImageViewCreateInfo){INFO(IMAGE_VIEW_CREATE_INFO),
        .image=image,.viewType=VK_IMAGE_VIEW_TYPE_2D,.format=format,.subresourceRange=range
    },NULL,&view));
    VkBuffer buf;
    CHECK(vkCreateBuffer(device,&(VkBufferCreateInfo){INFO(BUFFER_CREATE_INFO),
        .size=N*N*4,.usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT},NULL,&buf));
    vkGetBufferMemoryRequirements(device,buf,&req);
    VkDeviceMemory host=allocate(req,VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    CHECK(vkBindBufferMemory(device,buf,host,0));

    VkPipelineLayout layout;
    CHECK(vkCreatePipelineLayout(device,&(VkPipelineLayoutCreateInfo){INFO(PIPELINE_LAYOUT_CREATE_INFO)},NULL,&layout));
    VkRect2D rect={{0,0},{N,N}};
    VkPipelineShaderStageCreateInfo stages[]={shader(vert,sizeof vert,VK_SHADER_STAGE_VERTEX_BIT),
                                              shader(frag,sizeof frag,VK_SHADER_STAGE_FRAGMENT_BIT)};
    VkGraphicsPipelineCreateInfo pipeline={INFO(GRAPHICS_PIPELINE_CREATE_INFO),
        .pNext=&(VkPipelineRenderingCreateInfo){INFO(PIPELINE_RENDERING_CREATE_INFO),
            .colorAttachmentCount=1,.pColorAttachmentFormats=&format},
        .layout=layout,.stageCount=2,.pStages=stages,
        .pVertexInputState=&(VkPipelineVertexInputStateCreateInfo){INFO(PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO)},
        .pInputAssemblyState=&(VkPipelineInputAssemblyStateCreateInfo){INFO(PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO),
            .topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST},
        .pViewportState=&(VkPipelineViewportStateCreateInfo){INFO(PIPELINE_VIEWPORT_STATE_CREATE_INFO),
            .viewportCount=1,.pViewports=&(VkViewport){0,0,N,N,0,1},.scissorCount=1,.pScissors=&rect},
        .pRasterizationState=&(VkPipelineRasterizationStateCreateInfo){INFO(PIPELINE_RASTERIZATION_STATE_CREATE_INFO),
            .lineWidth=1},
        .pMultisampleState=&(VkPipelineMultisampleStateCreateInfo){INFO(PIPELINE_MULTISAMPLE_STATE_CREATE_INFO),
            .rasterizationSamples=VK_SAMPLE_COUNT_1_BIT},
        .pColorBlendState=&(VkPipelineColorBlendStateCreateInfo){INFO(PIPELINE_COLOR_BLEND_STATE_CREATE_INFO),
            .attachmentCount=1,.pAttachments=&(VkPipelineColorBlendAttachmentState){.colorWriteMask=15}}};
    VkPipeline pipe;
    CHECK(vkCreateGraphicsPipelines(device,VK_NULL_HANDLE,1,&pipeline,NULL,&pipe));
    VkCommandPool pool;
    CHECK(vkCreateCommandPool(device,&(VkCommandPoolCreateInfo){INFO(COMMAND_POOL_CREATE_INFO),
        .queueFamilyIndex=q},NULL,&pool));
    VkCommandBuffer cmd;
    CHECK(vkAllocateCommandBuffers(device,&(VkCommandBufferAllocateInfo){INFO(COMMAND_BUFFER_ALLOCATE_INFO),
        .commandPool=pool,.commandBufferCount=1},&cmd));
    CHECK(vkBeginCommandBuffer(cmd,&(VkCommandBufferBeginInfo){INFO(COMMAND_BUFFER_BEGIN_INFO)}));
    VkImageMemoryBarrier barrier={INFO(IMAGE_MEMORY_BARRIER),.image=image,.subresourceRange=range,
        .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,
        .newLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,.dstAccessMask=VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT};
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
                         0,0,NULL,0,NULL,1,&barrier);
    vkCmdBeginRendering(cmd,&(VkRenderingInfo){INFO(RENDERING_INFO),.renderArea=rect,.layerCount=1,
        .colorAttachmentCount=1,.pColorAttachments=&(VkRenderingAttachmentInfo){INFO(RENDERING_ATTACHMENT_INFO),
            .imageView=view,.imageLayout=barrier.newLayout,.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR,
            .storeOp=VK_ATTACHMENT_STORE_OP_STORE,.clearValue.color.float32={0,0,1,1}}});
    vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pipe);
    vkCmdDraw(cmd,3,1,0,0);
    vkCmdEndRendering(cmd);
    barrier.oldLayout=barrier.newLayout;
    barrier.newLayout=VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
    barrier.srcAccessMask=barrier.dstAccessMask;
    barrier.dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT;
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,
                         0,0,NULL,0,NULL,1,&barrier);
    vkCmdCopyImageToBuffer(cmd,image,barrier.newLayout,buf,1,&(VkBufferImageCopy){
        .imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1},.imageExtent=extent});
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,
        &(VkMemoryBarrier){INFO(MEMORY_BARRIER),.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,
            .dstAccessMask=VK_ACCESS_HOST_READ_BIT},0,NULL,0,NULL);
    CHECK(vkEndCommandBuffer(cmd));
    CHECK(vkQueueSubmit(queue,1,&(VkSubmitInfo){INFO(SUBMIT_INFO),.commandBufferCount=1,
        .pCommandBuffers=&cmd},VK_NULL_HANDLE));
    CHECK(vkQueueWaitIdle(queue));
    void *data;
    CHECK(vkMapMemory(device,host,0,VK_WHOLE_SIZE,0,&data));
    uint32_t *pixels=data;
    printf("center=%08x corner=%08x\n",pixels[N*N/2+N/2],pixels[0]);
    if (pixels[N*N/2+N/2]!=0xff0000ff || pixels[0]!=0xffff0000) return 1;
    puts("VENUS-DRAW-PASS");
#ifdef WSI
    VkSurfaceCapabilitiesKHR caps;
    CHECK(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(gpu,ws,&caps));
    REQUIRE(caps.supportedUsageFlags & VK_IMAGE_USAGE_TRANSFER_DST_BIT);
    CHECK(vkGetPhysicalDeviceSurfaceFormatsKHR(gpu,ws,&count,NULL));
    REQUIRE(count);
    VkSurfaceFormatKHR formats[count];
    CHECK(vkGetPhysicalDeviceSurfaceFormatsKHR(gpu,ws,&count,formats));
    VkSwapchainKHR swap;
    CHECK(vkCreateSwapchainKHR(device,&(VkSwapchainCreateInfoKHR){
        INFO(SWAPCHAIN_CREATE_INFO_KHR),.surface=ws,.minImageCount=caps.minImageCount,
        .imageFormat=formats[0].format,.imageColorSpace=formats[0].colorSpace,
        .imageExtent={width,height},.imageArrayLayers=1,.imageUsage=VK_IMAGE_USAGE_TRANSFER_DST_BIT,
        .preTransform=caps.currentTransform,.compositeAlpha=VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR,
        .presentMode=VK_PRESENT_MODE_FIFO_KHR,.clipped=VK_TRUE},NULL,&swap));
    CHECK(vkGetSwapchainImagesKHR(device,swap,&count,NULL));
    VkImage targets[count];
    CHECK(vkGetSwapchainImagesKHR(device,swap,&count,targets));
    VkFence ready;
    CHECK(vkCreateFence(device,&(VkFenceCreateInfo){INFO(FENCE_CREATE_INFO)},NULL,&ready));
#ifndef _WIN32
    int animate = getenv("PROBE_ANIMATE") != NULL;
#endif
    for (unsigned frame = 0;; ++frame) {
        int flip = frame & 1;
        CHECK(vkResetFences(device,1,&ready));
        uint32_t idx;
        CHECK(vkAcquireNextImageKHR(device,swap,UINT64_MAX,VK_NULL_HANDLE,ready,&idx));
        CHECK(vkWaitForFences(device,1,&ready,VK_TRUE,UINT64_MAX));
        CHECK(vkResetCommandPool(device,pool,0));
        CHECK(vkBeginCommandBuffer(cmd,&(VkCommandBufferBeginInfo){INFO(COMMAND_BUFFER_BEGIN_INFO)}));
        barrier.image=targets[idx];
        barrier.oldLayout=VK_IMAGE_LAYOUT_UNDEFINED;
        barrier.newLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        barrier.srcAccessMask=0;
        barrier.dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,
                             0,0,NULL,0,NULL,1,&barrier);
        vkCmdBlitImage(cmd,image,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,targets[idx],barrier.newLayout,1,
            &(VkImageBlit){.srcSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1},.srcOffsets={{0,flip ? N : 0,0},{N,flip ? 0 : N,1}},
            .dstSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1},.dstOffsets[1]={width,height,1}},VK_FILTER_NEAREST);
        barrier.oldLayout=barrier.newLayout;
        barrier.newLayout=VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
        barrier.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
        barrier.dstAccessMask=0;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,
                             0,0,NULL,0,NULL,1,&barrier);
        CHECK(vkEndCommandBuffer(cmd));
        CHECK(vkQueueSubmit(queue,1,&(VkSubmitInfo){INFO(SUBMIT_INFO),.commandBufferCount=1,
            .pCommandBuffers=&cmd},VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
#ifndef _WIN32
        feedback();
#endif
        CHECK(vkQueuePresentKHR(queue,&(VkPresentInfoKHR){INFO(PRESENT_INFO_KHR),.swapchainCount=1,
            .pSwapchains=&swap,.pImageIndices=&idx}));
        puts("VULKAN-QUEUED");
#ifdef _WIN32
        MSG msg;
        while (PeekMessage(&msg,NULL,0,0,PM_REMOVE)) {
            TranslateMessage(&msg);
            DispatchMessage(&msg);
        }
        Sleep(200);
        if (frame == 49) break;
#else
        if (!animate) break;
        REQUIRE(wl_display_roundtrip(display) >= 0);
        usleep(200000);
#endif
    }
#ifdef _WIN32
    CHECK(vkDeviceWaitIdle(device));
    DestroyWindow(hwnd);
#else
    dispatch();
#endif
#endif
    return 0;
}
