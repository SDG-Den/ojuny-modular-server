{ self, inputs, ... }: {

  flake.nixosConfigurations.modular-marvin = inputs.nixpkgs.lib.nixosSystem {
    system = "x86_64-linux";
    modules = [
      self.modules.nixos.host-imports
    ];
  };

}
