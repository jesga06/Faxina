# O Faxina em um NixOS de verdade, em uma máquina virtual que some no fim.
faxina: {
  name = "faxina-nixos";

  nodes.maquina =
    { pkgs, ... }:
    {
      virtualisation.memorySize = 2048;
      users.users.ana = {
        isNormalUser = true;
        uid = 1000;
      };
      environment.systemPackages = [
        faxina
        (pkgs.writeShellScriptBin "python3-faxina" ''exec ${pkgs.python3}/bin/python3 -B "$@"'')
        pkgs.figlet
        pkgs.xvfb-run
        pkgs.dbus
      ];
      fonts.packages = [ pkgs.dejavu_fonts ];
      security.polkit.enable = true;
      services.flatpak.enable = true;
      xdg.portal = {
        enable = true;
        extraPortals = [ pkgs.xdg-desktop-portal-gtk ];
        config.common.default = "*";
      };
      # A mesma biblioteca que o Faxina usa, para chamar a lógica sem abrir a janela.
      environment.etc."conferir.py".text = ''
        import os, sys
        sys.path.insert(0, "${faxina}/share/faxina")
        from faxina import fontes, instalador, lembrete, limpeza, nix, novaversao, orfas, sobras

        assert os.getuid() == 1000 and nix.base() and fontes.suportado()
        assert not (fontes.base_debian() or fontes.base_fedora() or fontes.base_arch())
        assert novaversao.forma() == novaversao.NIX
        assert lembrete.programa() == ["/run/current-system/sw/bin/faxina"], lembrete.programa()
        assert not nix.falta_reiniciar()
        apps, erros = fontes.listar_tudo()
        assert not erros, erros
        # O figlet veio da configuração. A pasta dele não é sobra em nenhuma das duas buscas.
        for c in (".config/figlet", ".config/saiu", ".var/app/org.exemplo.Saiu"):
            os.makedirs(os.path.expanduser(f"~/{c}"))
            with open(os.path.expanduser(f"~/{c}/a"), "w") as arq:
                arq.write("x")
        assert [o.id for o in orfas.procurar()] == ["org.exemplo.Saiu"], orfas.procurar()
        for nome, certo in (("figlet", 0), ("saiu", 1)):
            achadas = sobras.procurar(fontes.App(fontes.APPIMAGE, f"/home/ana/{nome}.AppImage", nome, nomes=[nome]), apps)
            assert len(achadas) == certo, (nome, achadas)
        assert limpeza.flatpaks_sem_uso(levantar=True) == []
        with open("/tmp/comando", "w") as arq:
            arq.write(limpeza.comando_raiz({c.id for c in limpeza.CATEGORIAS})[3])
        with open("/tmp/instalar", "w") as arq:
            arq.write(nix.aqui(instalador.INSTALAR_FLATPAK))
        print("tudo certo")
      '';
    };

  testScript = ''
    maquina.wait_for_unit("multi-user.target")
    ana = "sudo -iu ana "

    with subtest("Reconhece o NixOS e o que vem da configuração"):
        print(maquina.succeed(ana + "python3-faxina /etc/conferir.py"))

    with subtest("Os comandos com senha existem e funcionam"):
        maquina.succeed("mkdir -p /var/lib/systemd/coredump && touch /var/lib/systemd/coredump/core.teste")
        print(maquina.succeed("sh -c \"$(cat /tmp/comando)\" 2>&1"))
        maquina.succeed("test ! -e /var/lib/systemd/coredump/core.teste")

    with subtest("O roteiro do .flatpak baixado chega até o Flatpak"):
        maquina.succeed("echo estragado > /tmp/a.flatpak")
        saida = maquina.fail("sh -c \"$(cat /tmp/instalar)\" faxina /tmp/a.flatpak $(sha256sum /tmp/a.flatpak | cut -c1-64) 2>&1")
        print(saida)
        assert "error:" in saida and "not found" not in saida, saida

    with subtest("Todas as telas abrem"):
        saida = maquina.succeed(ana + "env FAXINA_TELAS=/tmp/telas GDK_BACKEND=x11 GSK_RENDERER=cairo xvfb-run -s '-screen 0 1280x900x24' dbus-run-session -- faxina --autoteste 2>&1")
        print(saida)
        maquina.succeed("test -s /tmp/telas/limpeza.png && test -s /tmp/telas/servicos.png")
        maquina.fail("test -e /tmp/telas/repositorios.png")
        maquina.copy_from_machine("/tmp/telas")
  '';
}
