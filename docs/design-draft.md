# 構成設計メモ（確認待ち）

## 目的

NixOSホスト上のKVMで用途を分離する。最終的なゲスト構成はユーザー回答で確定する。
GitHub接続アカウントは `yuki-dempa`。保存先と公開範囲は確認待ち。

## 調査結果

2026-11-30に https://www.whonix.org/wiki/KVM を確認。

- 公式のKVM用QCOW2と同梱XMLを利用する。VirtualBox OVAの変換は採用しない。
- 現行手順は `qemu:///session` を利用する。旧来のシステムlibvirtネットワーク構成をそのまま適用しない。
- 現行公式構成にはホストブリッジを作らないVM間ネットワークがある。公式XMLを取得・検査してからNixOSの依存パッケージと接続方法を決定する。
- イメージの署名検証後にのみインポートする。ディスクイメージと秘密情報はGit管理しない。

## 実装時の受け入れ条件

1. NixOSモジュールの評価が通る。
2. Workstationに外部向けNICがないことを検査できる。
3. Gateway停止時にWorkstationから外部へ通信できないことを実機で確認する。
4. VMディスク、認証情報、ハードウェア固有の秘密がリポジトリに含まれない。
5. 適用手順、署名検証手順、起動順、更新方法と復旧方法を日本語で記載する。
6. 実機で未実施の試験を明記し、Nixの評価だけで匿名性や分離を保証しない。

## 確定した構成

- NixOSホストとWhonix Gateway/Workstation。
- Intel/AMD x86_64対応、16GB RAM。既存設定なし。
- リポジトリ名は `nixos-whonix`、公開。接続アカウントは `yuki-dempa`。
- 実機固有のディスク・CPUモジュール設定はnixos-generate-configで生成する。

## 公式XMLの調査記録

参照先 `Whonix/whonix-libvirt` は `Kicksecure/libvirt-dist` に移動している。
調査したコミットは `b5754e099d668447abd743d419b94ff921b35027`。
これは開発元のソース調査であり、リリースアーカイブ同梱XMLとの一致は未確認。

- [Gateway XML](https://github.com/Kicksecure/libvirt-dist/blob/b5754e099d668447abd743d419b94ff921b35027/usr/share/libvirt-dist/xml/Whonix-Gateway.xml): 外向きNICは `user` / `passt`。内部NICはUDPで、宛先 `127.0.0.1:5577`、ローカル `127.0.0.1:6688`。
- [Workstation XML](https://github.com/Kicksecure/libvirt-dist/blob/b5754e099d668447abd743d419b94ff921b35027/usr/share/libvirt-dist/xml/Whonix-Workstation.xml): UDPの内部NICのみ。宛先 `127.0.0.1:6688`、ローカル `127.0.0.1:5577`。
- `Whonix-Custom-Workstation.xml` も同じ内部NIC構成。NixOSゲストを選ぶ場合の参考になるが、ゲスト側の固定IP・DNS・経路設定と動作検証が別途必要。
- GatewayのCPUは `cpuset=0`、Workstationは `cpuset=1`。CPU番号だけでは物理コアの分離を証明できないため、実機のSMTトポロジーを確認する。
- 双方ともSPICEのクリップボードとファイル転送を無効化している。
- 内部UDPポートの開放をホストの外部インターフェースに追加する必要はない。同じホスト上のプロセスからの干渉までは、このネットワーク方式だけでは排除できない。
- NixOS側では `passt` とセッションlibvirtがQEMU実行ファイルを発見できる構成を検証する。Debian向け手順のパスやパッケージ名はそのまま転用しない。

実装はREADMEとmodules/whonix-host.nixを参照。NixOSの評価と6件の構成検査テストを実施済み。KVM実機試験は未実施。GitHub新規リポジトリ作成が公開作業の残件。
