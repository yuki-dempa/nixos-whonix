# EVALUATION PLACEHOLDER ONLY. Replace with nixos-generate-config output.
# Deliberately prevents installing this example with an invented disk layout.
{ lib, ... }: {
  fileSystems."/" = { device = "/dev/disk/by-label/REPLACE_WITH_REAL_ROOT"; fsType = "ext4"; };
  fileSystems."/boot" = { device = "/dev/disk/by-label/REPLACE_WITH_REAL_ESP"; fsType = "vfat"; };
  assertions = [{
    assertion = false;
    message = "Replace hosts/compartment/hardware-configuration.nix with generated hardware configuration before building/installing.";
  }];
}
