#!/bin/bash
set -eu
fetch() {
    local file=$PWD/dl/$1.tar.gz
    if ! test -f "$file"; then
        curl -fL --retry 3 "https://codeload.github.com/$2" -o "$file.part"
        mv "$file.part" "$file"
    fi
    echo "$3  $file" | sha256sum -c -
    mkdir -p "$1"
    tar xf "$file" -C "$1" --strip-components=1
}
fetch niri-src YaLTeR/niri/tar.gz/refs/tags/v26.04 134c602d8e0d53413a52d6cd58f9ce7e79a07d03288ee0a51ba1abd5db1b1ad9
fetch smithay Smithay/smithay/tar.gz/ff5fa7df392cecfba049ffed55cdaa4e98a8e7ef 2df0f01fd83ee01dc2fcd5976ac0004334b03ef567f467b6c511f11fc1c8a7b9
sed -i 's/"x11", "rwh_06"/"rwh_06"/' smithay/Cargo.toml
# Buildroot ships libdisplay-info 0.4. Use bindings for its ABI in both crates.
sed -i '/^libdisplay-info =/s/"0.3.0"/"=0.4.0"/' niri-src/Cargo.toml smithay/smithay-drm-extras/Cargo.toml
# GLib previously enabled select_biased! indirectly for the IPC server.
sed -i '/^futures-util =/s/"std", "io"/"std", "io", "async-await-macro"/' niri-src/Cargo.toml
cd niri-src
# Pin Smithay locally and exclude the GTK visual test workspace member.
sed -i -e '/^git =/d; /^rev =/d; /^pango/d; /"niri-visual-tests",/d' \
    -e '/^\[workspace.dependencies.smithay\]$/a path = "../smithay"' \
    -e '/^\[workspace.dependencies.smithay-drm-extras\]$/a path = "../smithay/smithay-drm-extras"' Cargo.toml
sed -i '/^source = "git+https:\/\/github.com\/Smithay/d' Cargo.lock
# Remove optional text overlays. Callers already handle unavailable textures.
cd src/ui
sed -i '/^use pango/d' hotkey_overlay.rs config_error_notification.rs exit_confirm_dialog.rs screenshot_ui.rs mru.rs
sed -i '/let buffer = match render(1\.) {/,/^        };/c\        let buffer = None;' exit_confirm_dialog.rs
sed -i '/let action = match pango::parse_markup/,/^            };/d' hotkey_overlay.rs
for file in hotkey_overlay config_error_notification exit_confirm_dialog screenshot_ui mru; do
    sed -i '/^fn \(render\|render_panel\|generate_title_texture\)(/,/^}/ {
        /anyhow::Result.*{/a\    anyhow::bail!("Text overlays disabled")
        /anyhow::Result.*{/,$ { /anyhow::Result.*{/! { /^}/!d; }; }
    }' "$file.rs"
done
sed -i '/xwayland::satellite::setup/d' ../main.rs ../niri.rs
sed -i '/MutterX11InteropManagerState::new/s/move |_| true/|_| false/' ../niri.rs
sed -i '/ScreencopyManagerState::new/s/client_is_unrestricted/|_| false/' ../niri.rs
