if ($env.PWD != '/home/desktop/m3-project') { exit 1 }
let value = ([1 2 3] | math sum)
if ($value != 6) { exit 1 }
if ((^hello) != 'Hello, Buildroot!') { exit 1 }
if not ((^git diff -- sample.txt) | str contains '+xzedzed') { exit 1 }
^nu -n test.nu
if $env.LAST_EXIT_CODE != 0 { exit 1 }
'终端' | save --append terminal.txt
