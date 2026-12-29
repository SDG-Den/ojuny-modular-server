/* @menu
   displayname = "Users";
   icon = "avatar-default-symbolic";
   order = 10;
   description = "User Accounts";
   category = "01-Users";
*/

{ self, inputs, ... }: {

  flake.modules.nixos.users = { pkgs, ... }: {

    imports = [ ];

    config = {
      /* @option widget = "users"; label = "Accounts"; */
      users.users = {
        administrator = {
          isNormalUser = true;
          uid = 1000;
          description = "administrator";
          extraGroups = [ "networkmanager" "wheel" "video" "input" ];
          hashedPassword = "$y$j9T$Yw4d.eZmranrRiaDRX.11.$AXquF4BISj/yoRQzyZQbOK70ly1iTTBWFBVZHU3JhTA";
          openssh.authorizedKeys.keys = [ ];

        };
      };
      ojuny.primaryUser = "administrator";

    };

  };
}
