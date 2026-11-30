{ ... }: {
  imports = [ (if builtins.pathExists ./hardware-configuration.nix
    then ./hardware-configuration.nix else ./hardware-configuration.example.nix) ];
  compartment.whonix.enable = true;
  networking.hostName = "compartment";
  networking.networkmanager.enable = true;
  boot.loader.systemd-boot.enable = true;
  boot.loader.efi.canTouchEfiVariables = true;
  services.xserver.enable = true;
  services.xserver.displayManager.lightdm.enable = true;
  services.xserver.desktopManager.xfce.enable = true;
  time.timeZone = "Asia/Tokyo";
  i18n.defaultLocale = "ja_JP.UTF-8";
  users.users.operator = {
    isNormalUser = true;
    extraGroups = [ "wheel" "networkmanager" ];
  };
  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  system.stateVersion = "26.05";
}
