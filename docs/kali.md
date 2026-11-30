# 専用Kali Linux VM

Kali公式のQEMU用QCOW2を、Whonixとは別のVM `Kali-Linux` として追加します。管理はホストのwhonixユーザーで行い、NixOSホストにはKaliのツール群を直接インストールしません。既存のホスト設定を更新して再起動すると `kali-control` が利用できます。

- 4GiB RAM、2vCPU。16GBホストでWhonix 2台と併用してもVM割当は合計約8GB。
- 標準はオフライン（NICなし）。毎回 `kali-control start` はオフラインに戻します。
- `kali-control start --tor` でWhonix Gatewayのみにつなぎます。
- SPICEはローカルのみ。クリップボード、ファイル転送、ホスト共有、USB/GPUパススルー、自動起動を有効化しません。
- VMディスクはユーザー領域にコピーし、既存のディスク・定義には上書きしません。

## 公式イメージの取得と検証

[Kali公式のダウンロードページ](https://www.kali.org/get-kali/#kali-virtual-machines)から **QEMU / amd64** の `.7z` を取得してください。同じリリースディレクトリの `SHA256SUMS` と `SHA256SUMS.gpg` も取得します。[公式配布ディレクトリ](https://cdimage.kali.org/current/)も確認できます。VirtualBox用VDIやVMware用VMDKではなく、QEMU用イメージを使います。

[公式の署名検証手順](https://www.kali.org/docs/introduction/download-official-kali-linux-images/)に従って鍵を取得し、独立して確認したフィンガープリントと照合します。2026-11-30の調査時に公式手順が案内する鍵は `827C8569F2518CC677FECA1AED65462EC8D5E4C5`（2025署名鍵）です。鍵の更新がある場合は公式案内を確認してください。

ダウンロードした3ファイルを専用ディレクトリに置き、署名を確認してからアーカイブのハッシュを確認します。

```sh
cd "$HOME/Downloads/kali-verified"
# 実際のファイル名に置き換える
archive=kali-linux-VERSION-qemu-amd64.7z
gpg --verify SHA256SUMS.gpg SHA256SUMS
test -f "$archive" && sha256sum --check --ignore-missing SHA256SUMS
```

正しい鍵での署名成功と、対象アーカイブ名に対する `OK` の両方を確認するまで展開しません。ハッシュだけの確認では署名鍵の照合の代わりになりません。

```sh
7zz x "$archive" -oextracted
# findの出力から実際のQCOW2を1つ選ぶ
find extracted -type f -name '*.qcow2'
kali-control import "$HOME/Downloads/kali-verified/extracted/実際のファイル名.qcow2" --signature-verified
```

`--signature-verified` は利用者が上記の検証を済ませたことの宣言です。管理コマンド自身による暗号署名の検証ではありません。QCOW2形式、backing fileと外部data fileの不使用を検査し、`~/.local/share/whonix/images/Kali-Linux.qcow2` にコピーします。リポジトリにはイメージや認証情報を保存しません。

## オフラインで起動

```sh
kali-control start
virt-viewer --connect qemu:///session Kali-Linux
kali-control audit
kali-control status
```

公式QEMUイメージの初期ログインは公式案内に従ってください。調査時の既定ユーザー・パスワードはともに `kali` です。初回ログイン後、VM内の `passwd` で変更してください。ホストのwhonixユーザーのパスワードとは別です。

オフラインでは、取得済みPCAPの解析、ローカルファイルのフォレンジック、バイナリ解析、ハッシュ検証など、ネットワークを必要としない機能を利用できます。入力ファイルは取り込み前に内容と搬入方法を検討してください。共有フォルダやクリップボードを自動で開放する処理は含めません。

## Gateway経由で接続

この構成のWhonix内部ネットワークは1対1のUDP接続です。KaliはWorkstationの接続口を使うので、**KaliのTorモードとWhonix Workstationは同時に動かしません**。両方の管理コマンドで起動前に拒否し、操作を同じロックで直列化します。Kaliをオフラインで起動する場合はWorkstationと併用できます。

1. KaliとWhonix WorkstationをGUIから通常シャットダウンし、`status` で停止完了を確認します。
2. Gatewayのインポート・初期設定をREADMEどおりに済ませてください。
3. whonixユーザーで実行します。

```sh
kali-control start --tor
virt-viewer --connect qemu:///session Whonix-Gateway
virt-viewer --connect qemu:///session Kali-Linux
```

Gateway内のsystemcheckでTor接続を確認します。Kali内ではDHCPに頼らず、次の固定設定を行います。NIC名は `ip -br link` の表示で確認してください。

```sh
# Kali VM内で実行。ens3は実際のNIC名に置き換える。
ip -br link
interface=ens3
sudo nmcli connection add type ethernet ifname "$interface" con-name whonix-gateway \
  ipv4.method manual ipv4.addresses 10.152.152.12/18 \
  ipv4.gateway 10.152.152.10 ipv4.dns 10.152.152.10 \
  ipv6.method disabled
sudo nmcli connection up whonix-gateway
```

初回だけconnectionを追加します。以降は `nmcli connection up whonix-gateway` で接続します。設定値は[Whonixの他OS用Workstation手順](https://www.whonix.org/wiki/Other_Operating_Systems)を基にしています。KaliのNICはGatewayとのホスト内UDP接続だけで、NAT・ブリッジ・直接LAN接続を追加しません。

Kali内のTCP通信とDNSが通ることを確認してから更新します。

```sh
# Kali VM内で実行
sudo apt update
sudo apt full-upgrade
sudo apt install kali-linux-default
```

これによりKali公式の標準ツール群を利用できます。例としてNmap、Wireshark、Burp Suite、Metasploitなどがあります。パッケージ内容はKaliのリリースに従います。GPUパススルーはないのでGPU依存機能は利用できません。

Torモードは汎用TCPとDNS用です。UDP・ICMP・raw packet、LAN探索、無線モニタリング、リバース接続などをそのまま利用できるネットワークではありません。ブラウザのフィンガープリント対策も含め、KaliはWhonix Workstationの匿名性保護をすべて備えているわけではありません。KaliのインストールでWhonix自体の構成や更新機構は変更しません。

## 停止とモード変更

```sh
kali-control stop
kali-control status
# Kaliが停止したことを確認してから実行
kali-control start           # 必ずオフラインで起動
# または、Workstation停止中に
kali-control start --tor
```

稼働中のKaliのモードは変更しません。`stop` はACPI停止要求であり、完了を待ちません。GatewayはKali停止後も動作し続けることがあります。Gatewayを停止するとKaliのTor通信も止まります。未保存データのあるVMを強制停止する機能は追加していません。

監査は永続XMLと現在のXMLの両方についてNICと共有機能を検査します。直接virsh/virt-managerを操作できる同じホストユーザーからの変更を継続監視・防止する機能ではありません。管理コマンドを経由せずNICや共有デバイスを追加しないでください。

## 実機での確認

1. オフライン起動時、Kali内の `ip -br link` に外部NICがなく、通信できないことを確認。
2. Torモードで `kali-control audit` が成功し、Gatewayが停止すると新しいTCP接続・名前解決が失敗することを確認。
3. Workstation起動中のKali Tor起動、Kali Tor起動中の `whonix-control start` が拒否されることを確認。
4. Kali停止後の通常 `kali-control start` が、前回Torモードでもオフラインへ戻ることを確認。
5. ホスト再起動後にKaliが自動起動しないことを確認。

Cloud環境にはKVMデバイスがないため、Kaliイメージの実起動・ゲストの固定IP・Tor経由通信は未検証です。イメージの取得・初期設定・実機確認は対象PCで実施します。

出典: [公式QEMUインポート手順](https://www.kali.org/docs/virtualization/import-premade-qemu/)。同ページは調査時に取得できなかったため、公式[ドキュメントのソース](https://gitlab.com/kalilinux/documentation/kali-docs/-/blob/master/virtualization/import-premade-qemu/index.md)も確認しました。
