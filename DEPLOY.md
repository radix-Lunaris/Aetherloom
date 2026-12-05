# Docker服务端与HTTPS部署

Aetherloom控制服务与MySQL各用一个Docker容器，数据库不发布主机端口。容器通过私有Docker网络使用 `mysql:3306` 连接；容器的127.0.0.1各自独立，不能相互连接。

生产路径 `/opt/aetherloom`。客户端业务为HTTPS **47192**；面板为HTTPS **38443 + 16位随机路径**，二者不相邻。443不提供业务接口；80仅保留证书HTTP-01验证。

## 上传与首次构建

上传 `release/Aetherloom-Server.tar.gz`，执行 `tar -xzf Aetherloom-Server.tar.gz -C /opt/aetherloom` 解压（先建立目标目录）。包里有aetherloom、server、Compose、环境示例和说明。不要上传EXE、游戏目录、.venv或本机配置。

Ubuntu24.04安装Docker Engine/Compose和Nginx、Certbot。然后以root执行：

```bash
cd /opt/aetherloom
cp .env.example .env
chmod 600 .env
# 编辑.env，把两个MYSQL密码改为不同的随机密码；不改变软件账号密码。
docker compose build
docker compose up -d --wait mysql
docker compose run --rm --no-deps --entrypoint python control -m aetherloom.server init-root
docker compose up -d --wait control
curl --fail http://127.0.0.1:8765/health
```

init-root交互输入软件root账号密码，最低6位。已有root不要再次初始化。root改密通过SSH执行 `docker compose exec control python -m aetherloom.server reset-root`，交互输入新密码并撤销旧会话。普通软件账号通过面板创建。后端HTTP只绑定宿主机127.0.0.1:8765。

数据卷：`aetherloom-data`保存内容寻址块及保留的旧SQLite；`aetherloom-mysql`保存权威元数据。实际卷名带Compose项目前缀。不要执行 `docker compose down -v`。

## Nginx、证书与端口

域名 `artherlink.superyk7hero.online` 解析到ECS。证书使用Let's Encrypt HTTP-01，不需要TXT记录；80端口的验证目录和certbot.timer用于自动续期。

`server/nginx.conf.template`用于配置47192业务入口与38443面板入口；替换域名、端口和安全路径。生产配置含16位路径，不提交仓库。也可在私有部署profile含api_url/panel_path后，运行 `scripts/render_nginx.py --profile 私有profile.json --output 私有nginx.conf`，默认API47192、面板38443。

Nginx 的客户端入口承载 `/api/relay`，并屏蔽账号管理、账号目录和审计路由。账号目录通过面板安全路径访问，服务端按账号的可见范围返回字段。443 全部返回 404。

Nginx 模板和面板入口服务在登录路由用 `$remote_addr` 覆写 `X-Aetherloom-Client-IP`。使用 Docker 时，先检查控制服务只发布到宿主机回环地址，再把实际转发到控制容器的 Docker 网关地址加入 `.env` 的 `AETHERLOOM_TRUSTED_PROXY_IPS`。可用 `docker inspect aetherloom-control-1` 在本机核对容器网络网关，设置后重建控制容器。仅配置可信反代的确切 IP。

安全组及防火墙开放：SSH管理端口、80/TCP、47192/TCP、38443/TCP；P2P发现使用52861/UDP。MySQL3306和后端8765不开放公网。52861映射到control容器，只有HTTPS发出的短时能力凭据才得到端点发现回复；UDP失败时AUTO继续使用中继。

实例root初始密码、面板路径及交接资料只保存在本地 `.local/SERVER-HANDOFF.md`。软件账号令牌不进入游戏命令行。Bridge使用单次随机凭据和回环HTTP，不向外提供控制接口。

## 更新与备份

更新前备份两个数据卷及配置。MySQL逻辑备份示例（输出文件要保持私有）：

```bash
umask 077
mkdir -p backups
docker compose exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction --routines --triggers aetherloom' > backups/aetherloom.sql
# 内容寻址块不可省略；停control后备份aetherloom-data卷。
docker compose stop control
# 使用Docker卷备份工具完整备份aetherloom-data，记录与SQL备份的一致检查点。
docker compose build control
docker compose up -d --wait control
```

停服备份两个完整卷可取得更明确的一致检查点。恢复到空卷，并同时恢复MySQL元数据与对应块。仅恢复SQL而丢失blobs会导致世界无法校验。

原SQLite迁移工具：停API、备份旧数据后，在新MySQL空库运行 `docker compose run -T --rm --no-deps --entrypoint python control -m aetherloom.migrate_mysql /data/authority.db`。工具拒绝覆盖非空目标、逐表核对数量，保留原SQLite。切换失败使用迁移前镜像、Compose和原SQLite回退。不要在已迁移生产库重复运行。

## 网络受限环境

在联网机器准备Linux amd64/Python3.11依赖：

```bash
python -m pip download --only-binary=:all: --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --python-version 311 --implementation cp --abi cp311 -r server/requirements.txt -d wheelhouse
```

将wheelhouse和源码一并上传，使用 `docker compose -f compose.yaml -f compose.offline.yaml build` 及相同文件组合up。可在.env设置 `COMPOSE_FILE=compose.yaml:compose.offline.yaml`。镜像源分别由AETHERLOOM_PYTHON_IMAGE、AETHERLOOM_MYSQL_IMAGE指定；生产应核对官方摘要并固定。不能把未经核验的镜像当作官方镜像。

## 当前验证边界

服务端MySQL迁移、HTTPS、真实ECS中继及同机双进程Minecraft联机已通过；真实A→B→A接管与独立物品栏/经验也已验证。不同电脑、不同NAT及更多Mods组合尚未覆盖。范围见PLAY.md。

## 双端口 STUN（0.4.0a7）

Compose 使用同一应用镜像运行独立 `stun` 服务，内存上限 64 MiB，不连接 MySQL，不挂载存档卷。除原有 HTTPS 和 UDP 52861 外，主机防火墙及云安全组须允许入站 UDP 52718、52719。更新时先备份 SQL、存档卷及配置，确认无活动 Host，再运行 `docker compose up -d --no-deps --no-build --wait control` 和 `docker compose up -d --no-deps --no-build stun`。保留独立 MySQL 容器及既有 HTTPS 配置。`/health` 广告 STUN 端口，客户端优先将此双端口用于真实过滤测试；仅容器启动成功不能证明公网 UDP 已放行。

## v0.4.0a16 面板入口服务

升级时保留既有 .env、数据卷和 Nginx 配置。容器使用本机 /run/aetherloom-panel 下的 Unix socket，请先安装宿主机服务。将 server/panel_agent.py 和 aetherloom/panel_entry.py 分别安装到 /opt/aetherloom/panel-agent/server 和 /opt/aetherloom/panel-agent/aetherloom，目录及脚本归 root。将 server/aetherloom-panel.service 安装到 /etc/systemd/system，执行 systemctl daemon-reload 和 systemctl enable --now aetherloom-panel。首次启动会导入 /etc/nginx/sites-available/aetherloom-https 的现有入口并在私有目录 /var/lib/aetherloom-panel 持久化设置。改域名前先准备 DNS 和对应的有效证书，端口需在云安全组放行。试运行后从新入口登录确认，超时 180 秒回退。应用 UDP 使用 47192/udp，需配合 Docker、主机防火墙和云安全组；原有 TCP HTTPS 和 STUN 继续使用各自的端口。

## 存储与备份保留

内容块按 SHA-256 去重；正常提交成功后，旧版本独有内容进入回收，不保留无限历史世界副本。数据库保留历史清单用于父版本识别，不保证旧普通版本可下载。当前权威世界、未审批恢复候选和最近一次恢复前的版本受保护。

空闲时默认每 600 秒检查不可达块，标记满 3600 秒后分批删除；有活动 Host/上传/恢复上传时跳过。通过 AETHERLOOM_GC_INTERVAL、AETHERLOOM_GC_GRACE 设置检查周期和宽限秒数。SHA-256 地址不可直接原地覆盖，先原子提交新清单，再删除无引用的旧内容。

服务器升级备份只保留最近两份已完成副本。安装小时维护任务：
~~~sh
cp server/aetherloom-backup-retention.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now aetherloom-backup-retention.timer
~~~
执行 python3 scripts/prune_backups.py --root /opt/aetherloom/backups 先查看计划，加 --apply 才清理。最新保留副本校验失败、存在链接或路径异常时停止删除。备份保留工具不访问 Docker 存档卷，不清理其他项目。

面板入口单元必须保留 RuntimeDirectoryPreserve=yes：Docker 绑定挂载通信目录，运行期间删除重建目录会让容器继续引用旧 inode，导致面板设置接口返回 503。修复旧安装时，先检查是否存在活动 Host；只在无活动会话时重建控制容器以刷新目录绑定，禁止为此中断游戏。
