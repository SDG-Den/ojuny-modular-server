{ ... }:

{
  flake.modules.nixos.system-networking-backend =
    { lib, ... }:
    let
      facterPath = ../../facter.json;
      parsedFacter =
        if builtins.pathExists facterPath then
          builtins.tryEval (builtins.fromJSON (builtins.readFile facterPath))
        else
          {
            success = false;
            value = null;
          };
      facterHardware =
        if parsedFacter.success && builtins.isAttrs parsedFacter.value then
          parsedFacter.value.hardware or null
        else
          null;
      networkControllers =
        if
          builtins.isAttrs facterHardware && builtins.isList (facterHardware.network_controller or null)
        then
          facterHardware.network_controller
        else
          [ ];
      controllerNames = builtins.concatLists (
        map (
          controller:
          if builtins.isAttrs controller && builtins.isList (controller.unix_device_names or null) then
            builtins.filter (
              name: builtins.isString name && name != "" && name != "lo"
            ) controller.unix_device_names
          else
            [ ]
        ) networkControllers
      );
      detectedInterface = if controllerNames == [ ] then "eth0" else builtins.head controllerNames;
    in
    {
      options.ojuny.network = {
        mode = lib.mkOption {
          type = lib.types.enum [
            "dhcp"
            "static"
          ];
          default = "dhcp";
          description = "Addressing mode.";
        };

        detectedInterface = lib.mkOption {
          type = lib.types.str;
          default = detectedInterface;
          description = "Primary network interface derived from modules/facter.json, falling back to eth0 when the report is absent or unparseable.";
        };

        interface = lib.mkOption {
          type = lib.types.str;
          default = detectedInterface;
          description = "Primary network interface name. Defaults to the first non-loopback interface in modules/facter.json, falling back to eth0 when no report is available.";
        };

        address = lib.mkOption {
          type = lib.types.str;
          default = "192.168.1.10";
          description = "Static IPv4 address.";
        };

        prefixLength = lib.mkOption {
          type = lib.types.int;
          default = 24;
          description = "Static IPv4 prefix length.";
        };

        gateway = lib.mkOption {
          type = lib.types.str;
          default = "192.168.1.1";
          description = "Static default gateway.";
        };

        dns = lib.mkOption {
          type = lib.types.listOf lib.types.str;
          default = [
            "1.1.1.1"
            "8.8.8.8"
          ];
          description = "Static DNS servers.";
        };
      };

      options.ojuny.domain = lib.mkOption {
        type = lib.types.str;
        default = "lan";
        description = "Top-level local domain. Services are addressed as <subdomain>.<server-hostname>.<top-level-domain>.";
      };
    };
}
