{
  description = "NixOS host for a Whonix Gateway/Workstation and isolated Kali KVM guests";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";
  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      modules = [ self.nixosModules.default ./hosts/compartment/configuration.nix ];
      evaluationHost = nixpkgs.lib.nixosSystem {
        inherit system;
        modules = modules ++ [{
          # Only the CI fixture replaces the deliberately blocked hardware stub.
          disabledModules = [ ./hosts/compartment/hardware-configuration.example.nix ./hosts/compartment/hardware-configuration.nix ];
          fileSystems."/" = { device = "/dev/test-root"; fsType = "ext4"; };
          fileSystems."/boot" = { device = "/dev/test-esp"; fsType = "vfat"; };
        }];
      };
    in {
      nixosModules.default = import ./modules/whonix-host.nix;
      nixosConfigurations = nixpkgs.lib.optionalAttrs
        (builtins.pathExists ./hosts/compartment/hardware-configuration.nix) {
          compartment = nixpkgs.lib.nixosSystem { inherit system modules; };
        };
      checks.${system} = {
        host-evaluation = pkgs.runCommand "whonix-host-evaluation" {
          evaluatedDrv = builtins.unsafeDiscardStringContext evaluationHost.config.system.build.toplevel.drvPath;
        } ''
          echo "$evaluatedDrv" > "$out"
        '';
        topology = pkgs.runCommand "whonix-topology-tests" {
          nativeBuildInputs = [ pkgs.python3 ];
        } ''
          cd ${self}
          python -B -m unittest discover -s tests -v
          touch "$out"
        '';
      };
    };
}
