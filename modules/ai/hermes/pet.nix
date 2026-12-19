# Reika's desktop pet (Phase 5), built from the art package in assets/companion/pet/reika-kitsune/.
#
#   atlas    the package's own rig/bake.py, run in Nix: spritesheet.png, spritesheet.webp, pet.json.
#            default.nix installs pet.json + spritesheet.webp from it (via installFiles) into the
#            service's pets/reika-kitsune/.
#   contact  rig/contact.py on that atlas: per-state PNG sheets + GIFs, all.png, all.gif.
#   check    the package's own validator (tests/test_atlas.py), unchanged, in both of its modes:
#            1. REIKA_ATLAS_DIR = atlas  -> the format checks run on the Nix-built atlas;
#            2. no REIKA_ATLAS_DIR       -> it bakes in the sandbox, checks that bake, that baking twice
#                                           is byte-identical, and that it matches dist/ (mode 1 skips
#                                           that test, so mode 2 is required);
#            then the Nix atlas is compared with dist/spritesheet.png pixel for pixel.
#            Wired as checks.x86_64-linux.reika-pet in flake.nix.
#
# Only the files the rig and the validator read go into the store: reference/ (16 MB model.vrm,
# authoring script) and the contact sheets in dist/ stay out, so editing them rebuilds nothing.
{
  lib,
  runCommand,
  python3,
}:
let
  pkgDir = ../../../assets/companion/pet/reika-kitsune;

  src = lib.fileset.toSource {
    root = pkgDir;
    fileset = lib.fileset.unions [
      (pkgDir + "/constants.json")
      (pkgDir + "/palette.json")
      (pkgDir + "/parts.json")
      (pkgDir + "/parts")
      (pkgDir + "/rig")
      (pkgDir + "/tests")
      (pkgDir + "/dist/spritesheet.png")
    ];
  };

  python = python3.withPackages (ps: [
    ps.pillow
    ps.pytest
  ]);

  env = {
    nativeBuildInputs = [ python ];
    # The rig imports its modules from the read-only store path.
    PYTHONDONTWRITEBYTECODE = "1";
  };

  atlas = runCommand "reika-kitsune-pet" env ''
    python ${src}/rig/bake.py --constants ${src}/constants.json --out $out
  '';

  # One store path per installed file. hermesHomeFiles copies a value only if it is a path or
  # lib.isStorePath (moduleCommon.nix mkDocumentTree); "${atlas}/pet.json" is a file INSIDE a store
  # path, fails that test, and gets written as its own text (a 79-byte "spritesheet.webp").
  installFiles = lib.mapAttrs (name: _: runCommand "reika-kitsune-${name}" { } "cp ${atlas}/${name} $out") {
    "pet.json" = null;
    "spritesheet.webp" = null;
  };

  contact = runCommand "reika-kitsune-contact" env ''
    python ${src}/rig/contact.py --constants ${src}/constants.json \
      --atlas ${atlas}/spritesheet.png --out $out
  '';

  check = runCommand "reika-kitsune-validator" env ''
    set -o pipefail # `| tee` must not hide a failing test
    export HOME=$TMPDIR
    cd $TMPDIR
    mkdir -p $out
    pytest="pytest -p no:cacheprovider -v --rootdir=$TMPDIR ${src}/tests/test_atlas.py"

    echo "== validator on the Nix-built atlas (${atlas})"
    REIKA_ATLAS_DIR=${atlas} $pytest | tee $out/nix-atlas.log
    echo "== validator on a sandbox bake (reproducibility, matches dist/)"
    $pytest | tee $out/sandbox-bake.log

    python - <<'EOF' | tee $out/dist-compare.log
    from PIL import Image
    a = Image.open("${atlas}/spritesheet.png").convert("RGBA")
    b = Image.open("${src}/dist/spritesheet.png").convert("RGBA")
    assert a.size == b.size and a.tobytes() == b.tobytes(), "Nix atlas differs from dist/spritesheet.png"
    print("Nix atlas == dist/spritesheet.png, pixel for pixel,", a.size)
    EOF
  '';
in
{
  inherit atlas installFiles contact check;
}
