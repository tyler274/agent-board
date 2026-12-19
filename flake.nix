{
  description = "agent-board — pinned Rust, wasm32, Python, and Node.js devShell";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    rust-overlay.url = "github:oxalica/rust-overlay";
    rust-overlay.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs = { self, nixpkgs, rust-overlay }:
    let
      supportedSystems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];

      forAllSystems = f:
        nixpkgs.lib.genAttrs supportedSystems (system: f system);

      mkPkgs = system:
        import nixpkgs {
          inherit system;
          overlays = [ rust-overlay.overlays.default ];
        };

      mkDevShells = system:
        let
          pkgs = mkPkgs system;
          rustToolchain = pkgs.rust-bin.fromRustupToolchainFile ./rust-toolchain.toml;
        in
        {
          default = pkgs.mkShell {
            name = "agent-board";
            packages = with pkgs; [
              rustToolchain
              clang
              lld
              cargo-deny
              python3
              nodejs_22
              lychee
              act
              git
              jq
            ];
            AGENT_BOARD_DEV_SHELL = "1";
          };
        };
    in
    {
      devShells = forAllSystems mkDevShells;
    };
}
