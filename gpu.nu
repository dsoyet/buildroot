mkdir /tmp/tools
^mount -t ext2 -o ro /dev/vdc /tmp/tools
require ($env.LAST_EXIT_CODE == 0) 'tools disk'
print 'GL-BEGIN'
^/bin/sh -c 'systemd-run --quiet --wait --pipe -p RuntimeMaxSec=35s -E LD_DEBUG=libs /tmp/tools/kmscube -c 900; echo GL-EXIT=$?' err> /tmp/gl-load
print (open --raw /tmp/gl-load | lines | where {|line| $line =~ 'calling init:|error|failed|drm|EGL' } | str join (char nl))
print 'VK-INFO'
^/bin/sh -c '/tmp/tools/vulkaninfo --summary; echo INFO-EXIT=$?'
^/bin/sh -c '/tmp/tools/vulkaninfo >/tmp/info; echo DETAIL-EXIT=$?'
print (open --raw /tmp/info | lines | where {|line| $line =~ 'VK_(KHR|EXT)_|driverID|deviceName|apiVersion' } | str join (char nl))
print 'VK-BEGIN'
$env.LD_DEBUG = 'libs'
^/bin/sh -c '/tmp/tools/draw && echo ok >/tmp/drawn; echo DRAW-EXIT=$?' err> /tmp/vk-load
hide-env LD_DEBUG
print (open --raw /tmp/vk-load | lines | where {|line| $line =~ 'calling init:|error|failed|venus|vulkan' } | str join (char nl))
require ("/tmp/drawn" | path exists) 'draw'
for i in 1..30 {
    ^/tmp/tools/draw 0 out> /dev/null
    require ($env.LAST_EXIT_CODE == 0) 'repeat'
}
print 'INTEL-BEGIN'
^/tmp/tools/draw 1
require ($env.LAST_EXIT_CODE == 0) 'Intel readback'
for i in 1..30 {
    ^/tmp/tools/draw 1 out> /dev/null
    require ($env.LAST_EXIT_CODE == 0) 'Intel repeat'
}
print 'GPU-END'
