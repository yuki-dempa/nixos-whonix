# 検証記録

実施日: 2026-11-30

- 固定したnixpkgs: 9aa1957a97793db1ac0df0b9f6a9d1da286a24f9 (nixos-26.05)
- `python3 -B -m unittest discover -s tests -v`: 15テスト成功（Whonix 6件・Kali 9件）。
- `nix flake check`: CI用ハードウェア設定によるNixOS toplevelのderivation評価と、同じ15テストをNixのPython環境でも成功。
- Cloud上の一時Nix環境でビルドの名前空間制約があったため、検証時だけ `--option sandbox false` を指定。配布するホスト設定ではNixのsandboxを無効化していない。
- `/dev/kvm` がない環境のため、KVM実起動、ユーザーlibvirtの実行、passt、Tor接続、漏れ試験、実機インストールは未検証。
- ホストOS全体のビルドは行っていない。実機ハードウェア設定を配置してからビルド・起動・READMEの受け入れ試験を行う必要がある。
- 署名済みWhonixリリースアーカイブの取得とインポートは実施していない。テストfixtureのXMLは開発元ソースの固定コミットから取得したもの。

## Kali追加分

- 公式QEMUイメージ用に、4GiB / 2vCPU / NICなしのVM定義を生成する管理コマンドを追加。
- オフラインとGateway専用UDPの往復切替、NIC・共有デバイス拒否、KaliとWorkstationのTor接続口の排他、起動時のオフライン復帰、既存VMへの上書き拒否を検査。
- 固定nixpkgsの `_7zz` をイメージ展開に追加。
- Kali公式配布ディレクトリと公式ドキュメントのソースで、QEMU版QCOW2と署名付きチェックサムの手順を確認。
- Kaliリリースアーカイブのダウンロード・実インポート・VM起動・ゲストNetworkManager設定・Tor接続は未実施。実機手順はdocs/kali.mdを参照。
