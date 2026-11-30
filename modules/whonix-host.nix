{ config, lib, pkgs, ... }:
let
  cfg = config.compartment.whonix;
  daemonConfig = pkgs.writeText "whonix-libvirtd.conf" ''
    log_outputs = "1:stderr"
  '';
  control = pkgs.writeShellApplication {
    name = "whonix-control";
    runtimeInputs = [ pkgs.libvirt pkgs.qemu_kvm pkgs.python3 pkgs.systemd pkgs.coreutils ];
    text = ''
      exec python3 ${../scripts}/control.py "$@"
    '';
  };
  kaliControl = pkgs.writeShellApplication {
    name = "kali-control";
    runtimeInputs = [ pkgs.libvirt pkgs.qemu_kvm pkgs.python3 pkgs.systemd pkgs.coreutils ];
    text = ''
      exec python3 ${../scripts}/kali.py "$@"
    '';
  };
in {
  options.compartment.whonix.enable = lib.mkEnableOption "Whonix KVM host tools";
  config = lib.mkIf cfg.enable {
    assertions = [{
      assertion = pkgs.stdenv.hostPlatform.system == "x86_64-linux";
      message = "This configuration requires an Intel/AMD x86_64 host with KVM.";
    }];
    virtualisation.libvirtd.enable = false;
    programs.virt-manager.enable = true;
    environment.systemPackages = with pkgs; [
      libvirt qemu_kvm passt virt-viewer gnupg xz curl git python3 _7zz control kaliControl
    ];
    # KVM selects Intel/AMD support from the hardware generated configuration.
    boot.kernelModules = [ "kvm" ];
    users.users.whonix = {
      isNormalUser = true;
      description = "Whonix VM operator";
      extraGroups = [ "kvm" ];
      # Set a password locally with passwd; no default password in Git/Nix store.
    };
    systemd.user.services.whonix-libvirtd = {
      description = "Unprivileged libvirt session for Whonix";
      path = [ pkgs.qemu_kvm pkgs.passt pkgs.coreutils ];
      unitConfig.ConditionUser = "whonix";
      requires = [ "whonix-virtlogd.service" ];
      after = [ "whonix-virtlogd.service" ];
      serviceConfig = {
        Type = "notify";
        ExecStart = "${pkgs.libvirt}/sbin/libvirtd --config ${daemonConfig}";
        Restart = "on-failure";
        UMask = "0077";
      };
    };
    systemd.user.services.whonix-virtlogd = {
      description = "Unprivileged QEMU log daemon";
      unitConfig.ConditionUser = "whonix";
      serviceConfig = {
        Type = "notify";
        ExecStart = "${pkgs.libvirt}/sbin/virtlogd";
        Restart = "on-failure";
        UMask = "0077";
      };
    };
    # Never open UDP 5577/6688 to the LAN; the templates bind loopback only.
    networking.firewall.enable = true;
  };
}
