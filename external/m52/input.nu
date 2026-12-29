# With the default PS/2 pointer, a host click must reach IRQ12 in the guest.
def mouse-irqs [] {
    open --raw /proc/interrupts | lines | where {|s| $s =~ '^\s*12:'} | first | split row -r '\s+' | where {|s| $s =~ '^\d+$'} | first 4 | each { into int } | math sum
}
let before_click = (mouse-irqs)
print 'MOUSE-READY'
for i in 1..50 {
    sleep 100ms
    if (mouse-irqs) > $before_click { break }
}
require ((mouse-irqs) > $before_click) 'PS/2 mouse interrupt'
print 'MOUSE-PASS'
