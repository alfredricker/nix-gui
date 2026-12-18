{ config, lib, pkgs, ... }:
let
  cfg = config.programs.nix-gui;
  inherit (lib) mkOption types;
  profile = "${config.home.homeDirectory}/.local/state/nix/profiles/nix-gui";
  helper = pkgs.writeShellApplication {
    name = "nix-gui-system";
    runtimeInputs = [ pkgs.coreutils pkgs.nix pkgs.git ];
    text = ''
      work=$(mktemp -d)
      trap 'rm -rf "$work"' EXIT
      cp -R ${lib.escapeShellArg (toString cfg.systemSource)}/. "$work/"
      chmod -R u+w "$work"
      cd "$work"
      case "$1" in
        update) nix flake update ${lib.escapeShellArgs cfg.updateInputs} ;;
        rebuild) ;;
        *) exit 2 ;;
      esac
      /run/current-system/sw/bin/nixos-rebuild switch --flake "path:$work#${cfg.host}" --no-write-lock-file
      printf '\nNIX_GUI_LOCK='
      base64 -w0 flake.lock
      printf '\n'
    '';
  };
in {
  options.programs.nix-gui = {
    enable = lib.mkEnableOption "Nix GUI";
    package = mkOption {
      type = types.package;
      default = pkgs.callPackage ./package.nix {};
    };
    displayName = mkOption { type = types.str; default = config.home.username; };
    accent = mkOption { type = types.strMatching "#[0-9a-fA-F]{6}"; default = "#793562"; };
    channel = mkOption { type = types.str; default = "github:NixOS/nixpkgs/nixos-26.11"; };
    favorites = mkOption {
      type = types.listOf types.str;
      default = [ "vlc" "krita" "blender" "obs-studio" "inkscape" "libreoffice-fresh" ];
    };
    powerActions = mkOption {
      type = types.listOf (types.enum [ "suspend" "reboot" "poweroff" ]);
      default = [ "suspend" "reboot" "poweroff" ];
    };
    systemSource = mkOption {
      type = types.nullOr types.path;
      default = null;
      description = "Immutable system flake source (inputs.self.outPath) for authenticated rebuilds.";
    };
    host = mkOption { type = types.strMatching "[a-zA-Z0-9_-]+"; default = "nixos"; };
    publish = mkOption {
      default = null;
      description = "Optional Git repository for successful system lock updates.";
      type = types.nullOr (types.submodule {
        options = {
          remote = mkOption { type = types.str; };
          branch = mkOption { type = types.str; default = "main"; };
        };
      });
    };
    updateInputs = mkOption { type = types.nonEmptyListOf types.str; default = [ "nixpkgs" ]; };
  };
  config = lib.mkIf cfg.enable {
    assertions = [{
      assertion = cfg.systemSource == null || lib.hasPrefix "/nix/store/" (toString cfg.systemSource);
      message = "nix-gui needs a Nix store snapshot of the system flake.";
    }];
    home.packages = [ cfg.package ] ++ lib.optional (cfg.publish != null) pkgs.git;
    home.sessionPath = [ "${profile}/bin" ];
    home.sessionVariablesExtra = ''
      export XDG_DATA_DIRS="${profile}/share:''${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
    '';
    xdg.configFile."nix-gui/settings.json".text = builtins.toJSON {
      inherit (cfg) publish systemSource accent channel displayName favorites powerActions host;
      systemHelper = if cfg.systemSource == null then null else lib.getExe helper;
    };
  };
}
