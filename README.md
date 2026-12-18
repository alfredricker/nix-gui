# Nix GUI

A GTK 4 desktop app for managing personal software, NixOS updates and power on GNOME. Run `nix run .` to preview it. This uses your real account and power controls. System actions appear only when a system snapshot is configured.

![Overview with a plum accent](docs/overview.png)

The app includes Inter and uses a recolored version of the standard Nix snowflake from [NixOS artwork](https://github.com/NixOS/nixos-artwork). The sidebar uses layered gradients to simulate frosted glass.

## Home Manager

Use Nix with flakes and nix-command enabled. Add this flake to the system inputs once it is hosted, with `inputs.nix-gui.inputs.nixpkgs.follows = "nixpkgs";`. Pass the system inputs via `home-manager.extraSpecialArgs = { inherit inputs; };`. In the user's Home Manager module, use the following settings.

```nix
{ inputs, ... }:
{
  imports = [ inputs.nix-gui.homeManagerModules.default ];
  programs.nix-gui = {
    enable = true;
    displayName = "Britt";
    accent = "#6c2454";
    favorites = [ "vlc" "krita" "blender" "inkscape" ];
    channel = "github:NixOS/nixpkgs/nixos-26.11";
    powerActions = [ "suspend" "reboot" "poweroff" ];

    # Optional system controls for NixOS with integrated Home Manager
    systemSource = inputs.self.outPath;
    host = "brittmej";
    updateInputs = [ "nixpkgs" "home-manager" ];
  };
}
```

For a self-contained system flake, copy `app/`, `home-manager.nix` and `package.nix` into `home/nix-gui/` and import `./nix-gui/home-manager.nix` instead. This is how the adjacent desktop configuration is set up. Refresh that copy when changing the app. The GNOME favorite ID is `io.github.alfredricker.NixGui.desktop`.

Sign out and back in after enabling the module. It adds the dedicated profile at `~/.local/state/nix/profiles/nix-gui` to PATH and XDG_DATA_DIRS. Discover searches the configured channel and shows up to 60 matches. The first search can take a while. My Apps lists only this profile. Personal installs survive system switches but aren't recorded in the system flake. Some packages require additional Nixpkgs configuration, such as permission to install unfree software.

## System updates

Use a self-contained, locked system flake with all hardware files included. Keep credentials outside the flake and Nix store. The user needs access to a graphical polkit agent and an administrator password. Rebuild uses a temporary copy of the deployed snapshot. Update runs `nix flake update` on the selected inputs in that copy before switching. The activated Home Manager configuration points to the new snapshot. A subsequent remote deployment will replace that snapshot with whatever you deploy.

## Optional Git publication

Publishing is off by default. Set up the desktop user's Git name and email, SSH key, verified host key and write access to the target branch first. The GUI uses SSH batch mode, so unlock passphrase-protected keys in the session agent. Only the public key belongs on GitHub.

```nix
programs.nix-gui.publish = {
  remote = "git@github.com:OWNER/REPOSITORY.git";
  branch = "main";
};
```

Commit and publish the configuration change yourself, then deploy that same revision. The confirmation shows the destination. Before updating, Nix GUI clones the branch as the user and checks the tracked files against the deployed snapshot. A successful system update commits only a changed `flake.lock` and pushes without force. App changes, power actions and plain rebuilds never publish. Pull the new lock on any other admin machine before deploying again.

If the push fails after switching, the new system remains active. Use **Updates → Retry** to publish the saved lock without another rebuild. If the branch moved, reconcile the lock from `$XDG_STATE_HOME/nix-gui/pending.json` (normally `~/.local/state/nix-gui/pending.json`) manually. Retry clears the pending record when the remote already contains that lock. The app never edits your working checkout.

## Checks

```sh
nix build
PYTHONPATH=app python3 -m unittest discover -s tests -v
```

The tests use temporary local Git repositories and simulate privileged operations.
