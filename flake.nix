{
  description = "Nix GUI for GNOME";
  inputs.nixpkgs.url = "github:nixos/nixpkgs/nixos-26.11";
  outputs = { self, nixpkgs }: {
    homeManagerModules.default = import ./home-manager.nix;
    packages = nixpkgs.lib.genAttrs [ "x86_64-linux" "aarch64-linux" ] (system: {
      default = nixpkgs.legacyPackages.${system}.callPackage ./package.nix {};
    });
  };
}
