# NixOS + KVM + Whonix

16GB RAMのIntel/AMD x86_64 PC向けに、NixOSホスト上でWhonix GatewayとWorkstationを別VMとして動かす構成です。NixOS 26.05をflake.lockで固定します。

```text
Internet / Tor
      │
   passt                 NixOS host (operator / whonix users)
      │
Whonix-Gateway (2GB, 1 vCPU)
      │ loopback UDP 6688 ⇄ 5577
Whonix-Workstation (2GB, 1 vCPU)
      └ external NICなし
```

ホスト用の管理アカウント `operator` とVM専用の `whonix` を分離します。`whonix` はsudo権限・システムlibvirt管理権限を持ちません。VMは `qemu:///session` で実行し、rootのlibvirtdは有効化しません。ホスト自身の通信は通常回線です。匿名用途の操作はWorkstation内で行ってください。

これは実機向けの導入用構成です。Cloud上ではKVM実起動・Tor接続・漏れ試験を行えていません。ホスト管理者や同じwhonixユーザーのプロセスはVMと内部通信に干渉でき、ホスト侵害から保護する構成ではありません。

## Kali Linuxを追加する

専用Kali VM（4GiB・2vCPU）を追加できます。公式QEMUイメージを署名付きチェックサムで確認して取り込み、`kali-control` で操作します。標準はNICなし、`--tor` を指定するとWhonix Gateway経由に切り替えます。KaliのTorモードとWhonix Workstationは同時起動を拒否します。導入・標準ツール群・ゲスト設定・ネットワーク機能の制約は [Kali手順](docs/kali.md) を参照してください。

## 1. NixOSを導入する

UEFI起動、VT-x/AMD-V対応CPU、16GB RAM、十分なSSD空き容量を用意します。CPUベンダーは固定しません。BIOS/UEFIで仮想化を有効化してください。ISOはNixOS公式から取得します。

ディスクのパーティション作成・暗号化・フォーマット・マウントは対象PCで行います。このリポジトリには既存ディスクを消去するスクリプトを含めません。停止中のVMやスワップからの情報取得も考慮する場合は、インストール時にLUKSを設定してください。

NixOSインストーラーでルートを `/mnt`、ESPを `/mnt/boot` にマウントした後、rootシェルで実行します。

```sh
nix-shell -p git
nixos-generate-config --root /mnt
git clone https://github.com/yuki-dempa/nixos-whonix.git /mnt/etc/nixos/compartment
cd /mnt/etc/nixos/compartment
cp /mnt/etc/nixos/hardware-configuration.nix hosts/compartment/hardware-configuration.nix
# flakeのGitソースに変更を含める。ハードウェア設定は公開にpushしない。
git add hosts/compartment/hardware-configuration.nix
nixos-install --flake .#compartment
nixos-enter --root /mnt -c 'passwd operator'
nixos-enter --root /mnt -c 'passwd whonix'
```

同梱の `hardware-configuration.example.nix` はインストールに使えない見本です。実機で生成した `hardware-configuration.nix` を配置してGitに追加するまで、インストール対象 `nixosConfigurations.compartment` は生成しません。起動方式はUEFI/systemd-bootを前提にしており、Legacy BIOS機ではboot設定を変更してください。初期パスワード・秘密鍵は含まれません。

再起動後、通常のホスト管理はoperatorで行います。VM操作はデスクトップからwhonixユーザーとしてログインしてください。`sudo whonix-control` は使いません。GUIのある通常ログインによりユーザーsystemdとXDG_RUNTIME_DIRが利用できます。

## 2. 公式Whonixイメージの取得と署名確認

[Whonix公式KVM手順](https://www.whonix.org/wiki/KVM)から、安定版LXQt KVMアーカイブと対応するOpenPGP署名 `.asc` をダウンロードします。公式ページで現在のバージョンとホスト要件を確認してください。VirtualBox用OVAの変換は使用しません。

同ページから署名検証手順へ進み、公式署名鍵を入手し、**鍵のフィンガープリントを公式の案内と照合**してからインポートします。署名対象のファイル名を指定して検証します。

```sh
# 実際に取得したファイル名に置き換える
archive="$HOME/Downloads/Whonix-LXQt-VERSION.Intel_AMD64.qcow2.libvirt.xz"
gpg --verify "$archive.asc" "$archive"
```

鍵の身元、署名成功、終了コード0を確認するまで展開・インポートしないでください。チェックサム一致だけでは署名検証の代わりになりません。確認後、whonixユーザーで展開します。

```sh
mkdir -m 700 "$HOME/whonix-import"
tar -xSvf "$archive" -C "$HOME/whonix-import"
whonix-control import "$HOME/whonix-import" --signature-verified
```

`--signature-verified` は利用者による確認の宣言であり、コマンド自身が署名を検証する機能ではありません。必ず先に上記の検証を行ってください。アーカイブ内の公式XMLとQCOW2を利用します。将来の公式テンプレート変更で検査に失敗した場合、検査を外す前に変更内容を確認してください。

インポートは次を行います。

- GatewayのNICが `passt` と内部UDP、WorkstationのNICが内部UDPのみであることを確認。
- 内部UDPの両端が公式の127.0.0.1:5577/6688の組であることを確認。
- SPICEのネットワーク待受・クリップボード・ファイル転送、ホスト共有デバイスを拒否。
- QCOW2形式とbacking file不使用、CPU affinityの利用可否を確認。
- `~/.local/share/whonix/images/` にスパースコピーし、ディスクの参照とNixOSのQEMUパスのみ調整。
- 既存VM・ディスクへの上書きを拒否し、自動起動を無効化。

途中失敗した場合は `whonix-control status` と対象ディレクトリを調べてください。自動削除・ロールバックは行いません。既存ファイルのある状態で繰り返しても上書きしません。

## 3. 起動と日常操作

whonixユーザーのデスクトップで実行します。

```sh
whonix-control start
virt-viewer --connect qemu:///session Whonix-Gateway
virt-viewer --connect qemu:///session Whonix-Workstation
whonix-control audit
whonix-control status
whonix-control stop
```

Gatewayから起動しますが、Gatewayのプロセス起動はTor接続完了を意味しません。両VMの初回ウィザードと更新を完了し、VM内の `systemcheck` が成功してから利用してください。Tor BrowserはWorkstation内のものを使います。VM内のアカウントやパスワードは公式イメージの案内に従って設定してください。

`stop` はWorkstation、Gatewayの順にACPIシャットダウンを要求します。終了完了まで待つ機能ではないため、`status` で停止を確認してからホストを終了します。未保存作業があるVMを強制停止するコマンドは組み込みません。

起動前は永続XML、起動後は稼働中XMLも検査します。ただしこれは構成検査です。同じユーザーによる直接のvirsh操作や、起動後のVM変更を常時監視・防止するものではありません。virt-managerでNICや共有機能を追加しないでください。

公式XMLのCPU割当はGateway=論理CPU0、Workstation=論理CPU1、各1vCPUを維持します。`lscpu -e=CPU,CORE,SOCKET` でSMTの同一物理コアに割り当たっていないか確認し、必要なら公式KVMのCPU pinning手順に従って変更します。物理コアの分離はこのリポジトリでは自動保証しません。各VM2GBなので、16GBのうち残りをホストに使えます。

## 4. 実機での受け入れ試験

個人情報を扱う前に、次を実施してください。

1. 両VMのsystemcheckが成功し、WorkstationのTor BrowserでTor接続確認が成功する。
2. `whonix-control audit` が通り、Workstationに外向きNICがない。
3. GatewayをGUIから停止し、`virsh -c qemu:///session list --name` にGatewayがないことを確認する。
4. Workstationからキャッシュされていない新しいページへの接続、名前解決、IPv4・IPv6の直接接続を試し、どれも外部へ到達しないことを確認する。必要ならホストの物理NICでパケットを記録して検証する。
5. Gatewayを再起動してsystemcheckを実行し、Workstationの通信が復旧する。
6. ホスト再起動後もVMが自動起動せず、ログインして `whonix-control start` から起動できる。

ホストのFirefox等からのTor確認は、この構成の試験にはなりません。期待と違う通信を観測した場合は利用を止めて設定を確認してください。

## 更新・復旧

ホストはoperatorで、ローカルの実機ハードウェア設定を維持して更新します。

```sh
cd /etc/nixos/compartment
sudo nix flake update
sudo nixos-rebuild boot --flake .#compartment
```

起動しない場合はブートメニューから以前のNixOS世代を選びます。稼働中の即時切替を避け、VM停止後に再起動してください。`system.stateVersion` は更新のたびに変えません。

WhonixのOS更新はGateway/Workstationそれぞれで公式手順に従って行います。イメージを再インポートして上書き更新する方式ではありません。再導入する場合は、両VM停止を確認してディスクとセッション定義を暗号化した保存先にバックアップし、復旧手順を確認してから明示的に移行してください。VMのバックアップには閲覧履歴や秘密情報が含まれ得ます。

VM定義の保存例（whonixユーザー）:

```sh
virsh -c qemu:///session dumpxml Whonix-Gateway > gateway-backup.xml
virsh -c qemu:///session dumpxml Whonix-Workstation > workstation-backup.xml
```

障害調査:

```sh
journalctl --user -u whonix-libvirtd -u whonix-virtlogd -b
ls -l /dev/kvm
virsh -c qemu:///session list --all
```

## 開発と検証

```sh
python3 -B -m unittest discover -s tests -v
nix flake check
```

flake checkは仮のディスクを使うCI用ホストでNixOSの評価を行い、XML検査のテストを実行します。OS全体のビルドやKVM起動試験ではありません。実機構成のビルドは生成済みハードウェア設定を配置して `nix build .#nixosConfigurations.compartment.config.system.build.toplevel` で確認します。

公式XMLのテストfixtureは [Kicksecure/libvirt-dist](https://github.com/Kicksecure/libvirt-dist/tree/b5754e099d668447abd743d419b94ff921b35027) の同コミットから取得しました。実際のインポートには署名検証したリリース同梱XMLを使います。fixtureの改変テストはNIC追加、LAN待受、共有機能、QEMU拡張などの拒否を確認します。Kali追加分では、接続モード切替・Workstationとの相互排他・既存ディスクへの上書き拒否も確認します。

ライセンス: GPL-3.0-or-later（COPYING参照）。fixturesは上流由来で、上流の著作権・ライセンス条件を維持します。
