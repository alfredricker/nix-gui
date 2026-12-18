{ inter, writeText, stdenvNoCC, python3, gtk4, wrapGAppsHook4, gobject-introspection, adwaita-icon-theme, makeDesktopItem }:
let
  fonts = writeText "nix-gui-fonts.conf" ''
    <fontconfig>
      <include ignore_missing="yes">/etc/fonts/fonts.conf</include>
      <dir>${inter}/share/fonts</dir>
    </fontconfig>
  '';
  python = python3.withPackages (p: [ p.pygobject3 ]);
  desktop = makeDesktopItem {
    name = "io.github.alfredricker.NixGui";
    desktopName = "Nix GUI";
    exec = "nix-gui";
    icon = "io.github.alfredricker.NixGui";
    categories = [ "System" "Settings" ];
    keywords = [ "Updates" "Software" "Restart" "NixOS" ];
  };
in stdenvNoCC.mkDerivation {
  pname = "nix-gui";
  version = "0.1.0";
  src = ./app;
  nativeBuildInputs = [ wrapGAppsHook4 gobject-introspection ];
  buildInputs = [ gtk4 adwaita-icon-theme ];
  installPhase = ''
    mkdir -p $out/{bin,lib/nix-gui,share}
    cp *.py *.css icon.svg $out/lib/nix-gui/
    cp -r ${desktop}/share/applications $out/share/
    install -Dm644 icon.svg $out/share/icons/hicolor/scalable/apps/io.github.alfredricker.NixGui.svg
    makeWrapper ${python}/bin/python3 $out/bin/nix-gui --set FONTCONFIG_FILE ${fonts} --add-flags "$out/lib/nix-gui/main.py"
  '';
  meta.mainProgram = "nix-gui";
}
