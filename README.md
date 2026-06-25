# Simple Linear FEA Ubuntu CLI

Dockerコンテナ上のUbuntu環境で動く、コマンドベースの2D線形静解析アプリです。

解析エンジンは `Simple Linear FEA` と同じ `simple_linear_fea.py` を使っています。GUIやデスクトップアプリバンドルは含めず、Linux/Ubuntuコンテナで再現しやすいCLI実行に絞っています。

## 対応範囲

- 解析: 2D平面応力、微小変形、線形静解析
- 自由度: 各節点 `UX`, `UY`
- 要素: `CQUAD4` 4節点四角形、`CTRIA3` 3節点三角形
- 材料/特性: `MAT1`, `PSHELL`
- 境界条件: `SPC`, `SPC1` の成分 `1`, `2`
- 荷重: `FORCE` のグローバル `X/Y` 成分

未対応カードは警告として読み飛ばします。ソリッド、シェル曲げ、回転自由度、座標系変換、非線形、固有値、動解析は対象外です。

## ファイル構成

```text
simple-linear-fea-ubuntu-cli/
├── Dockerfile
├── README.md
├── run_sample.sh
├── simple_linear_fea.py
├── examples/
│   ├── cantilever_plate_100_nodes.deck
│   └── cantilever_plate_100_nodes.out.txt
└── tests/
    └── test_basic.py
```

## Dockerイメージをビルド

```bash
docker build -t simple-linear-fea-ubuntu-cli .
```

Docker Hubへ接続しづらい環境では、Ubuntu互換のベースイメージを指定してビルドできます。

```bash
docker build \
  --build-arg UBUNTU_IMAGE=public.ecr.aws/ubuntu/ubuntu:24.04 \
  -t simple-linear-fea-ubuntu-cli .
```

## 同梱サンプルを実行

```bash
mkdir -p results
docker run --rm \
  -v "$PWD/results:/work" \
  simple-linear-fea-ubuntu-cli \
  /app/examples/cantilever_plate_100_nodes.deck \
  -o /work/cantilever_plate_100_nodes.out.txt
```

結果は次に保存されます。

```text
results/cantilever_plate_100_nodes.out.txt
```

補助スクリプトを使う場合は次の1コマンドです。

```bash
./run_sample.sh
```

## 手元の入力ファイルを解析

カレントディレクトリにある入力デッキをコンテナへマウントして実行します。

```bash
docker run --rm \
  -v "$PWD:/work" \
  simple-linear-fea-ubuntu-cli \
  /work/your_model.deck \
  -o /work/your_model.out.txt
```

## サンプル入力を生成

```bash
mkdir -p generated
docker run --rm \
  -v "$PWD/generated:/work" \
  simple-linear-fea-ubuntu-cli \
  --write-sample /work/cantilever_plate_100_nodes.deck
```

## Dockerなしで直接実行

標準Pythonだけで動くため、Python 3がある環境では直接実行できます。

```bash
python3 simple_linear_fea.py examples/cantilever_plate_100_nodes.deck -o result_cantilever.txt
```

## テスト

ホスト側でテストする場合:

```bash
PYTHONPATH=. python3 -m unittest discover -s tests
```

コンテナ内でテストする場合:

```bash
docker run --rm --entrypoint python3 simple-linear-fea-ubuntu-cli -m unittest discover -s /app/tests
```

## 出力内容

- `NODAL DISPLACEMENTS`: 各節点の `UX`, `UY`, 変位ノルム
- `ELEMENT CENTROID STRESSES`: 各要素重心の `SX`, `SY`, `TXY`, von Mises応力
- `SUPPORT REACTIONS`: 拘束自由度の反力

## Disclaimer

Created as a personal project.
The views, opinions, and code expressed in this repository are my own and do not necessarily reflect those of my employer.
This project is not affiliated with, endorsed by, or officially supported by my employer.
