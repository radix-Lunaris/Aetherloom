"use strict";
(() => {
 const entries = new Map();
 const rows = `方块工坊|Block workshop|ブロック工房
像素世界|Pixel worlds|ピクセル世界
专属|Exclusive|専用
竹林熊猫|Bamboo panda|竹林のパンダ
岭南醒狮|Lion dancer|獅子舞
稻荷狐|Inari fox|稲荷狐
招福猫|Lucky cat|招き猫
铁盔骑士|Iron knight|鉄兜の騎士
雪岭羊|Alpine sheep|雪山の羊
荒原野牛|Prairie bison|草原のバイソン
松林浣熊|Pine raccoon|森のアライグマ
浮空草岛|Sky island|空の草原
钻石镐|Diamond pickaxe|ダイヤのツルハシ
下界之门|Nether portal|ネザーゲート
暮光灯笼|Twilight lantern|黄昏のランタン
落日古塔|Sunset pagoda|夕映えの塔
附魔书|Enchanted book|エンチャントの本
红石晶簇|Redstone crystals|レッドストーン結晶
雪夜木屋|Snow cabin|雪夜の山小屋
暂停动效|Pause motion|動きを止める
开启动效|Play motion|動きを再生
按住打散草方块，松开重组|Hold to scatter the block, release to reassemble|長押しでブロックを分解、離すと再構成
拨动光点|Disturb|揺らす
旋转光场|Rotate|回転
激起涟漪|Ripple|波紋
切换粒子造型|Next particle shape|次の形へ
移动拨动光点，按住拖动旋转，单击产生波纹|Move to disturb, drag to rotate, click for ripples|動かして揺らす、ドラッグで回転、クリックで波紋
散开|Scatter|分解
重组|Rebuild|再構成
快速导航|Quick navigation|クイック移動
搜索页面|Find a page|ページを検索
没有匹配的页面|No matching page|該当ページなし
切换主题|Switch theme|テーマ切替
房间预设优先。未配置的房间会在首次成功托管时采用当时的本地预设。|Room rules take priority. Your local rules initialize an unconfigured room on first successful hosting.|ルーム設定を優先。未設定なら初回ホスト成功時にローカル設定を適用します。
正版验证|Online authentication|オンライン認証
首页|Home|ホーム
账号|Accounts|アカウント
实例|Instance|インスタンス
实例库|Library|ライブラリ
共享|Shared|共有
共享世界|Shared worlds|共有ワールド
共享房间|Shared rooms|共有ルーム
源：|Source: |元：
刷新|Refresh|更新
自动扫描当前实例的本地世界，也可手动刷新；云存档副本不会列入。|Local worlds in the selected instance are scanned automatically. Refresh manually when needed; cloud-save copies are excluded.|選択中のインスタンスのローカルワールドを自動スキャンします。必要に応じて手動更新できます。クラウド保存のコピーは表示しません。
未记录|Not recorded|未記録
联机|Multiplayer|マルチプレイ
联机状态|Network status|接続状況
运行记录|Activity log|アクティビティログ
运行日志|Game log|ゲームログ
设置|Settings|設定
概览|Overview|概要
会话流|Session streams|接続ストリーム
账号管理|Account management|アカウント管理
面板管理|Panel administration|パネル管理
面板设置|Panel settings|パネル設定
页面授权|Panel access|パネル権限
用户中心|My profile|マイプロフィール
用户中心 ↗|My profile ↗|プロフィール ↗
用户菜单|Account menu|アカウントメニュー
我的账号|My account|マイアカウント
当前账号|Current account|現在のアカウント
个人资料|Profile|プロフィール
个人资料、头像与登录密码。|Profile, avatar and password.|プロフィール、アバター、パスワード。
头像|Avatar|アバター
昵称|Display name|表示名
邮箱|Email|メールアドレス
保存资料|Save profile|プロフィールを保存
更改密码|Change password|パスワードを変更
当前密码|Current password|現在のパスワード
新密码|New password|新しいパスワード
登录|Sign in|ログイン
登录 Aetherloom|Sign in to Aetherloom|Aetherloom にログイン
登录软件账号|Sign in to Aetherloom|Aetherloom にログイン
登录密码|Password|パスワード
登录控制中心|Sign in to the control panel|管理パネルにログイン
退出登录|Sign out|ログアウト
切换账号|Switch account|アカウント切替
欢迎回来|Welcome back|おかえりなさい
记住登录|Remember me|ログインを保持
记住登录状态|Remember me|ログインを保持
密码|Password|パスワード
账号名称|Username|ユーザー名
软件账号|Aetherloom account|Aetherloom アカウント
软件登录身份|Aetherloom sign-in|Aetherloom ログイン
输入软件账号|Enter your username|ユーザー名を入力
输入登录密码|Enter your password|パスワードを入力
显示密码|Show password|パスワードを表示
隐藏密码|Hide password|パスワードを隠す
显示|Show|表示
隐藏|Hide|非表示
保存|Save|保存
取消|Cancel|キャンセル
关闭|Close|閉じる
确认|Confirm|確認
创建离线角色|Create offline profile|オフラインプロフィールを作成
编辑离线角色|Edit offline profile|オフラインプロフィールを編集
保存离线角色|Save offline profile|オフラインプロフィールを保存
取消编辑|Cancel editing|編集をキャンセル
离线角色|Offline profiles|オフラインプロフィール
离线玩家名|Offline player name|オフラインプレイヤー名
当前离线身份|Active offline profile|使用中のオフラインプロフィール
离线启动|Play offline|オフライン起動
在线启动|Play online|オンライン起動
离线启动实例|Offline instance|オフラインで起動するインスタンス
本地游戏大厅|Local game lobby|ローカルゲームロビー
准备下一次冒险|Prepare your next adventure|次の冒険の準備
准备就绪|Ready|準備完了
游戏账号|Game profiles|ゲームプロフィール
当前实例|Current instance|現在のインスタンス
游戏实例|Game instance|ゲームインスタンス
游戏根目录|Game directory|ゲームフォルダー
添加游戏根目录|Add game directory|ゲームフォルダーを追加
选择根目录|Choose game directory|ゲームフォルダーを選択
选择游戏实例|Choose an instance|インスタンスを選択
尚未选择实例|No instance selected|インスタンス未選択
实例管理|Manage instance|インスタンス管理
实例图标|Instance icon|インスタンスアイコン
选择图标|Choose icon|アイコンを選択
选择实例图标|Choose an instance icon|インスタンスアイコンを選択
实例自带图标|Instance artwork|インスタンスのアイコン
按加载器自动|Use loader icon|ローダーのアイコンを使用
草方块|Grass block|草ブロック
蜜蜂|Bee|ミツバチ
狐狸|Fox|キツネ
南瓜|Pumpkin|カボチャ
矿石|Ore|鉱石
钻石|Diamond|ダイヤモンド
史莱姆|Slime|スライム
Forge 铁砧|Forge Anvil|Forge 金床
NeoForge 狐狸|NeoForge Fox|NeoForge キツネ
原版|Vanilla|バニラ
模组|Mods|Mod
资源包|Resource packs|リソースパック
原理图|Schematics|回路図
文件分类|File categories|ファイル分類
搜索本地文件|Search local files|ローカルファイルを検索
添加本地文件|Add local files|ローカルファイルを追加
打开目录|Open folder|フォルダーを開く
打开实例库|Open library|ライブラリを開く
打开游戏账号|Open game profiles|ゲームプロフィールを開く
打开设置|Open settings|設定を開く
查看共享世界|Browse shared worlds|共有ワールドを表示
查看共享房间|Browse shared rooms|共有ルームを表示
房间|Room|ルーム
房间名称|Room name|ルーム名
共享房间名称|Shared room name|共有ルーム名
房间成员|Room members|ルームメンバー
成员|Member|メンバー
房主|Owner|所有者
所有者|Owner|所有者
实例管理员|Instance admin|インスタンス管理者
服务器管理员|Server admin|サーバー管理者
服务器管理|Server management|サーバー管理
服务器所有者|Server owner|サーバー所有者
管理员|Admin|管理者
玩家|Player|プレイヤー
非成员|Not a member|メンバー外
权限组|Role|権限グループ
加入房间|Join room|ルームに参加
退出房间|Leave room|ルームから退出
移出房间|Remove member|メンバーを除外
转让房主|Transfer ownership|所有権を譲渡
设为当前房间|Select room|ルームを選択
已选中|Selected|選択中
当前绑定房间|Linked room|連携中のルーム
未绑定|Not linked|未連携
未绑定 ▸|Not linked ▸|未連携 ▸
选择或绑定共享房间|Choose or link a shared room|共有ルームを選択または連携
共同世界|Shared world|共有ワールド
共享接续|Continue together|一緒に続きをプレイ
本地世界|Local worlds|ローカルワールド
加载本地世界|Load local worlds|ローカルワールドを表示
下载首份副本|Download local copy|ローカルコピーを取得
离线恢复检查|Inspect recovery offline|復旧データをオフラインで確認
离线检查|Offline inspection|オフライン確認
恢复审批|Review recovery|復旧候補を確認
区块清理|Clean chunks|チャンクを整理
发布|Publish|公開
改名|Rename|名前を変更
删除|Delete|削除
编辑|Edit|編集
选择|Select|選択
复制 UUID|Copy UUID|UUID をコピー
UUID 已复制|UUID copied|UUID をコピーしました
解绑皮肤|Unlink skin|スキンの連携を解除
绑定皮肤|Link skin|スキンを連携
LittleSkin 皮肤绑定|LittleSkin skin link|LittleSkin スキン連携
角色名（多角色账号填写）|Profile name (if you have multiple profiles)|複数ある場合はプロフィール名を入力
皮肤角色（可选）|Skin profile (optional)|スキンプロフィール（任意）
留空时使用默认角色|Leave blank to use the default profile|空欄の場合は既定のプロフィール
留空将自动生成|Leave blank to generate automatically|空欄の場合は自動生成
名称须为 1–16 位英文字母、数字或下划线。|Use 1–16 letters, digits or underscores.|半角英数字とアンダースコアを1〜16文字で入力。
离线名称须为 1–16 个英文字母、数字或下划线|Use 1–16 letters, digits or underscores for the offline name.|オフライン名は半角英数字とアンダースコアを1〜16文字で入力してください。
离线角色不存在|Offline profile not found|オフラインプロフィールが見つかりません
这个 UUID 已属于现有角色|This UUID already belongs to a profile|この UUID は別のプロフィールに割り当てられています
删除此离线角色？|Delete this offline profile?|このプロフィールを削除しますか？
请选择有效头像|Choose a valid avatar|有効なアバターを選択してください
最大内存|Maximum memory|最大メモリ
手动输入内存（MiB）|Enter memory (MiB)|メモリを入力（MiB）
版本隔离|Separate game directories|バージョン別フォルダー
背景图可见度|Background visibility|背景画像の表示濃度
主题强调色|Accent color|アクセントカラー
界面主题|Theme|テーマ
跟随系统|System|システムに合わせる
亮色|Light|ライト
暗色|Dark|ダーク
自动|Automatic|自動
开启|On|オン
停用|Disable|無効化
启用|Enable|有効化
Java 选择|Java mode|Java の選択方法
已发现的 Java|Detected Java runtimes|検出された Java
扫描 Java|Scan for Java|Java を検索
扫描已安装的 Java|Scan installed Java|インストール済み Java を検索
手动指定 Java|Select Java manually|Java を手動で指定
自动使用推荐 Java|Use recommended Java|推奨 Java を使用
选择 Java|Browse for Java|Java を参照
下载推荐 Java|Download recommended Java|推奨 Java をダウンロード
运行目录|Working directory|実行フォルダー
自动使用实例隔离目录或游戏根目录|Use the instance or game directory automatically|インスタンスまたはゲームフォルダーを自動選択
游戏环境|Game environment|ゲーム環境
游戏窗口|Game window|ゲームウィンドウ
窗口模式|Window mode|ウィンドウモード
窗口|Windowed|ウィンドウ
全屏|Fullscreen|全画面
窗口宽度|Window width|ウィンドウ幅
窗口高度|Window height|ウィンドウの高さ
传输线程|Transfer workers|転送スレッド
传输与诊断|Transfers and diagnostics|転送と診断
日志级别|Log level|ログレベル
另存日志|Export log|ログをエクスポート
保存设置|Save settings|設定を保存
界面与启动|Appearance and launch|表示と起動
Host 预设|Host presets|ホストのプリセット
保存 Host 预设|Save Host presets|ホスト設定を保存
游戏模式|Game mode|ゲームモード
生存|Survival|サバイバル
创造|Creative|クリエイティブ
冒险|Adventure|アドベンチャー
旁观|Spectator|スペクテイター
允许 PVP|Allow PvP|PvP を許可
允许作弊|Allow cheats|チートを許可
局域网服务器设置|LAN server settings|LAN サーバー設定
难度|Difficulty|難易度
时间|Time|時間
天气|Weather|天候
沿用世界|Keep world setting|ワールド設定を使用
和平|Peaceful|ピースフル
简单|Easy|イージー
普通|Normal|ノーマル
困难|Hard|ハード
白天|Day|昼
正午|Noon|正午
夜晚|Night|夜
午夜|Midnight|深夜
晴天|Clear|晴れ
下雨|Rain|雨
雷暴|Thunderstorm|雷雨
玩家上限|Player limit|最大プレイヤー数
区块视距|View distance|描画距離
模拟距离|Simulation distance|シミュレーション距離
世界边界直径|World border diameter|ワールド境界の直径
游戏规则|Game rules|ゲームルール
允许列表|Allowlist|許可リスト
多个账号用逗号分隔|Separate usernames with commas|ユーザー名はカンマ区切り
留空：沿用游戏上限|Blank uses the game limit|空欄はゲームの上限を使用
留空：沿用游戏视距|Blank uses the game view distance|空欄はゲームの描画距離を使用
留空：沿用游戏模拟距离|Blank uses the game simulation distance|空欄はゲームのシミュレーション距離を使用
留空：沿用世界边界|Blank keeps the world border|空欄はワールド境界を維持
主导航|Main navigation|メインナビゲーション
辅助功能|Utilities|ユーティリティ
产品介绍|About Aetherloom|Aetherloom について
Aetherloom · 控制中心|Aetherloom · Control panel|Aetherloom · 管理パネル
Aetherloom 控制中心|Aetherloom control panel|Aetherloom 管理パネル
Aetherloom · 游戏大厅|Aetherloom · Game lobby|Aetherloom · ゲームロビー
Aetherloom 首页|Aetherloom home|Aetherloom ホーム
服务器|Server|サーバー
服务器地址|Server address|サーバーアドレス
https://服务器地址|https://server-address|https://サーバーアドレス
服务器概况|Server overview|サーバー概要
服务器资源|Server resources|サーバーリソース
服务器角色|Server role|サーバー権限
服务器账号|Server account|サーバーアカウント
服务信息|Service information|サービス情報
控制服务|Control service|制御サービス
服务运行正常|All services operational|サービスは正常です
运行中|Running|稼働中
已连接|Connected|接続済み
加密连接|Encrypted connection|暗号化接続
连接方式|Connection method|接続方法
最后刷新|Last updated|最終更新
实时快照|Live snapshot|最新の状態
实际路径|Active path|実際の経路
通道|Channel|チャネル
代次|Generation|世代
运行状态|Runtime status|稼働状況
状态|Status|状態
状态未知|Unknown status|状態不明
当前 Host|Current host|現在のホスト
当前 Host：|Current host: |現在のホスト：
暂无 Host|No host|ホストなし
主机 Host|Host|ホスト
玩家 Player|Player|プレイヤー
身份|Role|役割
筛选会话流|Filter streams|ストリームを絞り込む
筛选房间、玩家、路径或阶段|Filter by room, player, path or phase|ルーム、プレイヤー、経路、段階で絞り込む
筛选|Filter|絞り込み
筛选选项|Filters|絞り込み条件
检查会话流|Inspect streams|接続ストリームを確認
结束共享会话|End shared session|共有セッションを終了
连接路径与实时状态|Connection paths and live status|接続経路とリアルタイム状態
HTTPS 入口|HTTPS endpoint|HTTPS エンドポイント
HTTPS 域名|HTTPS domain|HTTPS ドメイン
HTTPS 入口、会话和页面授权。|HTTPS endpoint, sessions and access grants.|HTTPS エンドポイント、セッション、アクセス権。
安全路径|Private path|非公開パス
ICP备案号|ICP filing number|ICP 届出番号
监听地址|Listen address|待受アドレス
监听端口|Listen port|待受ポート
网页登录有效时长（秒）|Web session lifetime (seconds)|Web セッションの有効期間（秒）
保存并重启面板|Save and restart panel|保存してパネルを再起動
打开面板设置 →|Open panel settings →|パネル設定を開く →
界面偏好|Appearance|表示設定
界面偏好、服务信息与面板管理。|Appearance, service details and panel administration.|表示、サービス情報、パネル管理。
切换界面主题|Change theme|テーマを変更
跟随系统，或固定亮色、暗色。|Follow the system or use a fixed light or dark theme.|システム設定、ライト、ダークから選択。
进入用户中心 →|Open profile →|プロフィールを開く →
配置 HTTPS 入口、安全路径、会话有效期与页面授权。|Configure HTTPS, the private path, session lifetime and access.|HTTPS、非公開パス、有効期間、アクセス権を設定。
CPU 核心|CPU cores|CPU コア
系统负载|System load|システム負荷
磁盘使用|Disk usage|ディスク使用量
磁盘使用率|Disk usage|ディスク使用率
物理内存使用|Physical memory usage|物理メモリ使用量
内存使用率|Memory usage|メモリ使用率
可用内存|Available memory|利用可能メモリ
可用磁盘|Available storage|空きディスク容量
内存为宿主机指标；负载为最近 1 分钟平均值。|Memory is measured on the host. Load is the one-minute average.|メモリはホストの値、負荷は直近1分間の平均です。
版本|Version|バージョン
操作|Actions|操作
主机|Host|ホスト
初始密码|Initial password|初期パスワード
至少 6 位|At least 6 characters|6文字以上
1至32位，不包含空白|1–32 characters, no spaces|空白を含まない1〜32文字
创建账号|Create account|アカウントを作成
创建独立的软件账号|Create a separate Aetherloom account|専用の Aetherloom アカウントを作成
创建账号、分配角色或停用访问。|Create accounts, grant roles or disable access.|アカウント作成、権限付与、アクセスの無効化。
密码通过安全渠道交给使用者。|Share passwords through a secure channel.|パスワードは安全な方法で共有してください。
Admin · 服务器管理员|Admin · Server administrator|Admin · サーバー管理者
Player · 普通账号|Player · Standard account|Player · 一般アカウント
邀请一位旅人|Invite a player|プレイヤーを招待
持久世界|Persistent worlds|永続ワールド
世界目录|World directory|ワールドフォルダー
Host、状态与恢复审批|Host, status and recovery review|ホスト、状態、復旧確認
网络类型|Network type|ネットワーク種別
入站可达|Inbound filtering|着信フィルタリング
入站宽松|Endpoint-independent inbound|着信制限なし
入站中等|Address-restricted inbound|着信アドレス制限
入站严格|Port-restricted inbound|着信ポート制限
入站未测|Inbound not measured|着信未測定
入站端口不受限（单 IPv4 无法区分全锥与地址受限）|Ports unrestricted (full cone or address-restricted with one IPv4)|ポート制限なし（IPv4 が1つのためフルコーンとアドレス制限は判別不可）
NAT1/2 · 完全锥形 / 地址受限锥形|NAT1/2 · full cone / address-restricted|NAT1/2 · フルコーン / アドレス制限
NAT3 · 端口受限锥形|NAT3 · port-restricted cone|NAT3 · ポート制限コーン
公网映射|Public endpoint|パブリックエンドポイント
打洞进度|Hole-punch progress|ホールパンチの進捗
测量 NAT|Test NAT|NAT を測定
对端连接|Peer connections|ピア接続
中继|Relay|リレー
仅中继|Relay only|リレーのみ
P2P 直连|P2P direct|P2P 直接接続
通路|Route|経路
已就绪|Ready|準備完了
未连接|Disconnected|未接続
未测量|Not measured|未測定
未启动|Not started|未起動
空闲|Idle|待機中
准备中|Preparing|準備中
准备启动|Preparing to launch|起動準備中
可加入|Joinable|参加可能
游戏中|In game|プレイ中
等待恢复|Recovery pending|復旧待ち
等待玩家|Waiting for players|プレイヤー待ち
等待上报|Awaiting report|報告待ち
等待端点上报|Awaiting endpoint report|エンドポイント報告待ち
正在建立通路|Establishing route|経路を確立中
建立连接|Connecting|接続中
加载世界|Loading world|ワールドを読み込み中
同步世界|Syncing world|ワールドを同期中
同步中|Syncing|同期中
上传中|Uploading|アップロード中
上传存档|Uploading save|セーブをアップロード中
正在保存|Saving|保存中
申请托管|Requesting host lease|ホスト権を取得中
核验环境|Checking environment|環境を確認中
完成|Complete|完了
失败|Failed|失敗
已结束|Ended|終了
无打洞目标|No direct peers|直接接続の対象なし
房间内在线|Online in room|ルーム内オンライン
已加入世界|In world|ワールド参加中
本地连接|Local connections|ローカル接続
中转延迟|Relay latency|リレー遅延
对端延迟|Peer latency|ピア遅延
实时速度|Current speed|現在の速度
累计流量|Total traffic|累計転送量
任务进度|Task progress|タスクの進捗
启动或同步进度|Launch or sync progress|起動・同期の進捗
未选离线玩家|No offline profile selected|オフラインプロフィール未選択
无|None|なし
正常|Active|正常
已停用|Disabled|無効
暂无数据|No data yet|データなし
暂无活动连接|No active connections|有効な接続なし
当前没有连接流|No session streams|接続ストリームなし
暂无匹配的连接流|No matching streams|一致するストリームなし
暂无账号|No accounts yet|アカウントなし
暂无恢复候选|No recovery candidates|復旧候補なし
还没有实例记录|No instances yet|インスタンスなし
不支持 · |Unsupported · |非対応 · 
推荐 · |Recommended · |推奨 · 
管理|Manage|管理
恢复|Recover|復旧
连接状态|Connection status|接続状態
已保存|Saved|保存しました
操作已完成|Done|操作が完了しました
个人资料已保存|Profile saved|プロフィールを保存しました
服务版本、连接信息与界面偏好已移至右上角设置。|Find service details and appearance in Settings.|サービス情報や表示設定は右上の設定にあります。
暂无共享房间。可从下方发布本地世界。|No shared rooms yet. Publish a local world below.|共有ルームはまだありません。下からローカルワールドを公開できます。
没有发现已安装的 Java，可手动指定或下载推荐版本|No Java found. Browse or download the recommended version.|Java が見つかりません。手動で指定するか推奨版をダウンロードしてください。
登录已过期|Session expired|セッションの有効期限が切れました
请求失败，请稍后重试|Request failed. Try again later.|リクエストに失敗しました。後でもう一度お試しください。
请先登录 Aetherloom|Sign in to Aetherloom first|先に Aetherloom にログインしてください
请先加入此共享房间|Join this room first|先にこのルームに参加してください
请先结束当前游戏或任务|Finish the game or task first|先にゲームまたはタスクを終了してください
请先创建并选择离线角色|Create and select an offline profile first|先にオフラインプロフィールを作成して選択してください
无权修改该成员|You cannot change this member|このメンバーを変更する権限がありません
从熟悉的身份，继续今天的冒险。|Resume your adventure with a familiar profile.|いつものプロフィールで冒険を続けましょう。
一个人的世界，|A world of your own|自分だけのワールドも、
也可以是一群人的旅程。|can become a journey together.|みんなで旅する場所になります。
本地直接启程，或与朋友接续同一个世界。|Play locally or continue the same world with friends.|ローカルで遊ぶか、友人と同じワールドの続きを楽しめます。
使用当前离线角色，直接启动本地实例。|Launch the local instance with the active offline profile.|現在のオフラインプロフィールでローカル起動します。
进入已绑定房间，接续共同存档与联机会话。|Open the linked room to continue its shared save.|連携したルームから共有セーブの続きをプレイします。
从已有游戏根目录中选择要启动的实例。|Choose an installed instance from a game directory.|ゲームフォルダーから起動するインスタンスを選択します。
选择已安装的实例，不必改变熟悉的游戏习惯。|Choose an instance you already play.|普段遊んでいるインスタンスを選べます。
三步，回到世界。|Back to your world in three steps.|3ステップでワールドへ。
添加游戏根目录，选择已经安装的版本。|Add a game directory and choose an installed version.|ゲームフォルダーを追加し、インストール済みバージョンを選択します。
确认游戏身份|Confirm your game profile|ゲームプロフィールを確認
创建或选择离线角色，按需绑定皮肤。|Create or select an offline profile and optionally link a skin.|オフラインプロフィールを作成または選択し、必要ならスキンを連携します。
本地启动，或共享接续|Play offline or continue together|ローカル起動、または共有プレイ
单人直接离线启动；联机先绑定共享房间。|Play offline on your own, or link a room to play together.|一人ではオフライン起動、マルチプレイでは共有ルームを連携します。
Aetherloom 启动你已安装的游戏，不调用外部启动器。共享世界的本地副本请在房间页面管理。|Aetherloom launches your installed game. Manage local copies of shared worlds on the room page.|Aetherloom はインストール済みのゲームを起動します。共有ワールドのコピーはルーム画面で管理できます。
世界舞台与启动选项|World and launch options|ワールドと起動方法
支持的游玩方式|Play options|プレイ方法
本地启动 · 离线身份|Local play · Offline profile|ローカルプレイ · オフラインプロフィール
共享接续 · 共同存档|Play together · Shared save|共有プレイ · 共有セーブ
在线启动前，先登录软件账号，在共享页面选中房间并绑定本地实例。离线启动不需要软件账号。|Sign in and link a room to a local instance for online play. Offline play is available without signing in.|オンラインではログインして共有ルームをインスタンスに連携します。オフラインではログイン不要です。
管理离线角色与 LittleSkin 皮肤。游戏身份和软件账号相互独立。|Manage offline profiles and LittleSkin skins. Game profiles are separate from Aetherloom accounts.|オフラインプロフィールと LittleSkin を管理します。ゲームプロフィールと Aetherloom アカウントは別々です。
选择当前角色，或编辑、复制 UUID。删除前请确认对应存档身份。|Select a profile, edit it, or copy its UUID. Check the linked save identity before deleting.|プロフィールを選択、編集、UUID をコピーできます。削除前にセーブの識別情報を確認してください。
绑定到当前离线角色；多角色账号需填写角色名。|Link a skin to the active profile. Enter a profile name when the account has several.|選択中のプロフィールにスキンを連携します。複数ある場合はプロフィール名を入力してください。
管理当前实例的模组、资源包和原理图文件。|Manage mods, resource packs and schematics for this instance.|現在のインスタンスの Mod、リソースパック、回路図を管理します。
选中房间并绑定当前实例，即可回到首页在线启动。共同存档按房间独立管理。|Select a room to link this instance, then start online from Home. Each room has its own save.|ルームを選択してインスタンスを連携すると、ホームからオンライン起動できます。セーブはルームごとに管理します。
连接软件账号以查看共享世界。此处账号与离线游戏角色独立。|Sign in to browse shared worlds. This account is separate from the offline game profile.|共有ワールドを表示するにはログインしてください。オフラインプロフィールとは別のアカウントです。
查看房间状态、成员与绑定信息，或下载首份副本。|View room status, members and links, or download a local copy.|ルームの状態、メンバー、連携を確認し、コピーをダウンロードできます。
加载当前实例的本地世界，可发布为共享房间或进行区块清理。|Browse local worlds to publish a shared room or clean chunks.|ローカルワールドを選び、共有公開やチャンク整理を行えます。
查看共享会话、NAT、传输路径与对端连接。|Check shared sessions, NAT, network routes and peer connections.|共有セッション、NAT、接続経路、ピアを確認します。
查看启动、同步、连接和文件操作的最近记录。|Review recent launch, sync, connection and file activity.|起動、同期、接続、ファイル操作の履歴を確認します。
游戏环境、启动参数、界面与 Host 预设，集中在这里。|Configure your game environment, launch options, appearance and host presets.|ゲーム環境、起動、表示、ホストのプリセットを設定します。
选择外观主题、实例内存和运行方式。|Choose a theme, memory limit and launch behavior.|テーマ、最大メモリ、起動方法を選択します。
设置游戏客户端的窗口尺寸与显示模式。|Set the game window size and display mode.|ゲームのウィンドウサイズと表示モードを設定します。
调整共享世界传输并发和运行记录级别。|Adjust transfer concurrency and log verbosity.|転送の同時実行数とログレベルを調整します。
作为主机启动共享世界时使用的游戏与局域网服务器设置。|Game and LAN settings used when you host a shared world.|共有ワールドをホストする際のゲームと LAN 設定です。
使用服务器软件账号，继续管理你的世界。|Sign in with your server account to manage your worlds.|サーバーアカウントでログインして、ワールドを管理します。
这是 Aetherloom 软件账号，与 Minecraft 游戏身份无关。网页会话有有效期，过期后请重新登录。|Use your Aetherloom account. Sign in again when the web session expires.|Aetherloom アカウントを使用します。Web セッションの有効期限が切れたら再ログインしてください。
你的世界，|Your worlds,|あなたのワールドを、
由你掌握。|under your control.|あなたの手で。
你的世界，由你掌握。|Your worlds, under your control.|あなたのワールドを、あなたの手で。
一切尽在掌握。|Everything in view.|すべてを見渡す。
随时回来。|Come back anytime.|いつでも戻れます。
清晰的控制，从这一刻开始。|Manage your server from one place.|サーバーをひとつの場所で管理します。
账号、房间与权威存档，都在自己的服务器。|Accounts, rooms and authoritative saves live on your own server.|アカウント、ルーム、正規セーブは自分のサーバーにあります。
资源、世界与旅人，清晰可见。|See your resources, worlds and players at a glance.|リソース、ワールド、プレイヤーをひと目で確認。
接下来做什么？|What would you like to do?|次に行う操作
管理个人资料、头像与登录密码。|Manage your profile, avatar and password.|プロフィール、アバター、パスワードを管理します。
查看房间状态、当前 Host 和恢复候选。|View room status, the host and recovery candidates.|ルームの状態、ホスト、復旧候補を確認します。
查看每个连接的通道与实际路径。|Inspect the channel and route for each connection.|各接続のチャネルと実際の経路を確認します。
实例所有者、实例管理员和 Host 为独立身份，不由服务器角色直接替代。|Room owners, instance admins and hosts have separate roles.|ルーム所有者、インスタンス管理者、ホストはそれぞれ別の役割です。
持久世界与当前 Host|Persistent worlds and current hosts|永続ワールドとホスト
独立的软件登录身份|Separate application accounts|独立したアプリのアカウント
独立身份|Separate identity|独立したプロフィール
登录后接续你的共享世界。|Sign in to continue your shared world.|ログインして共有ワールドの続きをプレイします。
仅绑定皮肤，不改变离线角色的存档身份。|Skin links preserve the offline profile's save identity.|スキンを連携してもセーブの識別情報は変わりません。
让每一次相聚，都接续同一个世界。|Continue the same world every time you meet.|集まるたびに、同じワールドの続きを。
从客户端创建实例后，可以在这里查看。|Rooms created from the client appear here.|クライアントで作成したルームがここに表示されます。
创建第一个软件账号后，它会出现在这里。|New Aetherloom accounts appear here.|作成した Aetherloom アカウントがここに表示されます。
当前房间的成员和权限。|Members and permissions in this room.|このルームのメンバーと権限。
在玩家所在行选择成员、管理员或移除，然后保存。|Choose a role or remove a member, then save.|プレイヤーの権限または除外を選び、保存します。
当前房间没有成员|This room has no members|このルームにメンバーはいません
创建独立副本进行离线检查并提交恢复候选？|Create a separate copy for offline recovery review?|オフライン復旧確認用のコピーを作成しますか？
上一任 Host 已断开，可按云端副本恢复|The previous host disconnected. The cloud copy is available for recovery.|前のホストが切断されました。クラウドコピーから復旧できます。
上一位 Host 未完成上传。使用最近权威版本接管？|The previous host did not finish uploading. Take over from the latest cloud save?|前のホストはアップロードを完了していません。最新のクラウドセーブを引き継ぎますか？
本机有未提交的托管进度。继续将用云端版本覆盖它，无法撤销。确定继续？取消后可先做离线恢复检查。|An unsubmitted local save exists. Permanently overwrite it with the latest cloud save? Cancel to inspect the recovery copy offline.|未送信のローカルセーブがあります。クラウド版で上書きしますか？元に戻せません。キャンセルするとオフラインで確認できます。
房间上次使用不同的游戏 UUID。继续会使用当前角色，背包也按当前角色读取。继续？|This room last used a different UUID. Continue with the current profile and its inventory?|前回とゲーム UUID が異なります。現在のプロフィールと所持品で続行しますか？
生成清理副本？选择取消可仅预览。|Create a cleaned copy? Cancel to preview only.|整理済みコピーを作成しますか？キャンセルするとプレビューのみ表示します。
确认存档和当前离线角色匹配？|Confirm the save matches the active offline profile?|セーブと現在のオフラインプロフィールが一致していますか？
用候选生成新的权威存档版本？|Publish this recovery as the new authoritative save?|この復旧候補を新しい正規セーブとして公開しますか？
区块 InhabitedTime 阈值|Chunk InhabitedTime threshold|チャンクの InhabitedTime しきい値
暂无恢复候选|No recovery candidates|復旧候補なし
未设置游戏环境|Environment not set|ゲーム環境未設定
已是匹配当前实例的最新版|Already on the latest compatible version|互換性のある最新版です
Modrinth 没有该文件的匹配版本|No matching version on Modrinth|Modrinth に一致するバージョンがありません
检查更新|Check for updates|更新を確認
首字母|Initial|イニシャル
不可见|Hidden|非表示
仅查看|View only|閲覧のみ
可修改|Can edit|編集可
断开此流|Disconnect stream|このストリームを切断
Host 已断开 · 待恢复|Host disconnected · Recovery pending|ホスト切断 · 復旧待ち
仅直连|Direct only|直接接続のみ
已创建|Created|作成しました
已编辑|Updated|更新しました
材料|Materials|素材
GAME LOBBY|GAME LOBBY|ゲームロビー
LAUNCH CONTROL|LAUNCH CONTROL|起動設定
YOUR NEXT CHAPTER / 001|YOUR NEXT CHAPTER / 001|次の冒険 / 001
YOUR WORLD, TOGETHER|YOUR WORLD, TOGETHER|同じ世界を、みんなで
PRIVATE CONTROL PLANE|PRIVATE CONTROL PANEL|プライベート管理パネル
WELCOME BACK|WELCOME BACK|おかえりなさい
PREFERENCES|PREFERENCES|設定
GAME IDENTITY|GAME IDENTITY|ゲームプロフィール
INSTANCE CONTENT|INSTANCE CONTENT|インスタンス内容
GAME LIBRARY|GAME LIBRARY|ゲームライブラリ
SHARED WORLDS|SHARED WORLDS|共有ワールド
CONNECTION STATUS|CONNECTION STATUS|接続状況
ACTIVITY|ACTIVITY|履歴
INTERFACE|INTERFACE|表示設定
SERVICE|SERVICE|サービス
ADMINISTRATION|ADMINISTRATION|管理
QUICK ACTIONS|QUICK ACTIONS|クイック操作
0 个实例|0 instances|0 件のインスタンス
0 个账号|0 accounts|0 件のアカウント
/ 直连|/ direct|/ 直接
· 当前角色|· Active|· 使用中
· 所有者|· Owner|· 所有者
· 成员|· Members|· メンバー
下载匹配当前实例的版本|Download the compatible version|対応版をダウンロード
个对端|peers|ピア
人|players|人
位 ·|bit ·|ビット ·
删除共享房间|Delete shared room|共有ルームを削除
删除账号|Delete account|アカウントを削除
存档|Save|セーブ
已打通|Connected|接続済み
本机|Local|ローカル
此账号包含多个角色，请输入要绑定的角色名：|This account has multiple profiles. Enter the one to link:|複数のプロフィールがあります。連携する名前を入力してください：
转让房主给|Transfer ownership to|所有権の譲渡先：
选择候选 ID|Select recovery candidate ID|復旧候補 ID を選択
（中继|(relay|（リレー
个|items|件
个实例|instances|件のインスタンス
个账号|accounts|件のアカウント
候选ID（提交人、原始基准）|Candidate ID (author, base version)|候補 ID（提出者、元のバージョン）
受保护|Protected|保護済み
审批恢复 · 先确认所有Host已正常保存退出。恢复会新增权威版本，保留当前版本。|Review recovery after all hosts save and exit. The current version is retained.|すべてのホストが保存して終了してから復旧を承認してください。現在のバージョンは保持されます。
容量|Capacity|容量
所有者账号|Owner account|所有者アカウント
断开|Disconnect|切断
新密码（留空不修改，至少6位）|New password (leave blank to keep, 6+ characters)|新しいパスワード（変更しない場合は空欄、6文字以上）
权限|Permissions|権限
权限等级组|Permission group|権限グループ
此房间暂无待审批恢复候选|This room has no pending recoveries|このルームに保留中の復旧候補はありません
游戏环境（版本和加载器）|Game environment (version and loader)|ゲーム環境（バージョンとローダー）
物理内存|Physical memory|物理メモリ
的这条连接？|from this connection?|の接続を切断しますか？
管理共享房间|Manage shared room|共有ルームを管理
管理账号 ·|Manage account ·|アカウント管理 ·
账号已创建，请通过安全渠道告知使用者。|Account created. Share the details securely.|アカウントを作成しました。安全な方法でお知らせください。
连接中断，自动重试|Connection lost. Retrying automatically.|接続が切断されました。再試行します。
连接状态 ·|Connection status ·|接続状態 ·
连接策略|Connection policy|接続ポリシー
选项|Options|オプション
？客户端将无法再使用该房间。存档历史保留在服务端用于恢复。|? Players will lose access to the room. Save history remains available for recovery.|を削除しますか？ルームは利用できなくなります。セーブ履歴は復旧用に保持されます。
？已有登录将立即失效。拥有房间或正在托管的账号不能删除。|? Active sessions end immediately. Room owners and active hosts cannot be deleted.|を削除しますか？ログインはすぐに無効になります。ルーム所有者と稼働中のホストは削除できません。
请输入确认恢复|Type the confirmation phrase to restore|確認文を入力して復旧してください
输入“确认恢复”以批准，当前版本|Type RESTORE to approve. Current version|承認するには RESTORE と入力してください。現在のバージョン
恢复确认|Restore confirmation|復旧確認
房主不能退出或被移出，请先转让房间|Transfer ownership before the owner can leave|所有者が退出するには先に所有権を譲渡してください
软件账号已登录|Signed in to Aetherloom|Aetherloom にログインしました
已退出软件账号|Signed out of Aetherloom|Aetherloom からログアウトしました
正在准备|Preparing|準備中
不支持 ·|Unsupported ·|非対応 ·
推荐 ·|Recommended ·|推奨 ·
保存成功|Saved|保存しました
语言|Language|言語
重新登录|Sign in again|再ログイン
确认在线启动当前世界？|Start this shared world online?|この共有ワールドをオンラインで起動しますか？
倒计时结束后自动启动，可随时取消。|Starts automatically when the countdown ends. Cancel at any time.|カウントダウン終了後に自動で起動します。いつでもキャンセルできます。
自动启动倒计时|Automatic launch countdown|自動起動までのカウントダウン
正在确认 Host 名额…|Checking Host availability…|ホスト枠を確認しています…
确认启动|Start now|今すぐ起動
确认启动（{seconds}s）|Start now ({seconds}s)|今すぐ起動（{seconds}秒）
请先选择共享房间|Select a shared room first.|先に共有ルームを選択してください。
NAT 测量|NAT test|NAT 測定
测量中…|Testing…|測定中…
最近一次测量失败|Last test failed|前回の測定に失敗
正在计算存档 SHA-256|Preparing world SHA-256 checks|ワールドの SHA-256 計算を準備中
计算存档 SHA-256|Calculating world SHA-256|ワールドの SHA-256 を計算中
校验本地数据块 SHA-256|Verifying local blocks by SHA-256|ローカルブロックの SHA-256 を検証中
比对云端缺失块|Checking which blocks are missing in the cloud|クラウドに不足しているブロックを確認中
增量上传|Uploading changed blocks|差分をアップロード中
增量下载|Downloading changed blocks|差分をダウンロード中
下载 Java|Downloading Java|Java をダウンロード中
个文件|files|ファイル
个数据块|blocks|ブロック
{count} 线程|{count} threads|{count} スレッド
正在验证并提交云端版本|Verifying and committing the cloud version|クラウド版を検証して確定中
正在获取权威版本清单|Loading the authoritative save manifest|確定済みセーブの一覧を取得中
重建并验证文件|Rebuilding and verifying files|ファイルを再構築して検証中
安全替换世界文件|Applying verified world files|検証済みワールドファイルを反映中
权威存档提交成功|Cloud save committed|クラウドセーブを確定しました
权威存档校验与下载完成|Cloud save downloaded and verified|クラウドセーブのダウンロードと検証が完了
恢复候选上传完成|Recovery candidate uploaded|復元候補をアップロードしました
正在检查本地游戏文件与 Java|Checking local game files and Java|ゲームファイルと Java を確認中
正在启动 Minecraft|Starting Minecraft|Minecraft を起動中
Minecraft 已启动|Minecraft started|Minecraft を起動しました
游戏进程 {pid} 已启动|Game process {pid} started|ゲームプロセス {pid} を起動しました
正在加载指定世界，等待 Agent 与 LAN 就绪|Loading the selected world and waiting for the Agent and LAN|ワールドを読み込み、Agent と LAN の準備を待機中
正在启动游戏；等待连接与身份确认|Starting the game and waiting for connection and identity checks|ゲームを起動し、接続と認証を待機中
正在校验并同步云端权威存档|Verifying and syncing the authoritative cloud save|確定済みクラウドセーブを検証して同期中
权威存档同步完成，正在校验玩家数据并启动世界|Save synced. Checking player data and starting the world|同期完了。プレイヤーデータを確認してワールドを起動中
游戏已保存，正在等待存档关闭并上传|Saved. Waiting for world files to close before uploading|保存完了。ファイルを閉じてからアップロードします
账号不存在|Account does not exist|アカウントが存在しません
账号或密码错误|Incorrect account or password|アカウントまたはパスワードが違います
账号已被封禁|Account is suspended|アカウントは停止されています
账号已被管理员封禁|Your account was suspended by an administrator|管理者がアカウントを停止しました
账号已被永久封禁|Account is suspended indefinitely|アカウントは無期限停止です
封禁原因：{reason}|Reason: {reason}|停止理由：{reason}
将于 {time} 解封|Suspension lifts at {time}|{time} に停止が解除されます
登录已失效，请重新登录 Aetherloom|Your session ended. Sign in to Aetherloom again.|セッションが無効になりました。Aetherloom に再ログインしてください。
管理账号、权限和封禁期限。|Manage accounts, roles, and access suspensions.|アカウント、権限、停止期間を管理します。
账号状态|Account status|アカウントの状態
创建软件账号|Create an Aetherloom account|Aetherloom アカウントを作成
封禁|Suspend|停止
封禁账号|Suspend account|アカウントを停止
已封禁|Suspended|停止中
解封|Lift suspension|停止を解除
调整封禁|Edit suspension|停止設定を編集
解除封禁 ·|Lift suspension ·|停止を解除 ·
封禁时长|Suspension duration|停止期間
封禁后，该账号的现有会话会立即失效。|Suspending this account revokes all of its existing sessions.|停止すると、現在のセッションがすべて無効になります。
时长留空时永久封禁，需手动解封。|Leave all time fields blank for a suspension that must be lifted manually.|期間を空欄にすると、手動で解除するまで無期限に停止します。
封禁原因（可选）|Reason (optional)|停止理由（任意）
请填写大于零的时长，或全部留空。|Enter a duration greater than zero or leave all fields blank.|正の期間を入力するか、すべて空欄にしてください。
确认封禁|Confirm suspension|停止を確定
账号封禁已保存|Account suspension saved|停止設定を保存しました
最高权限 · Root|Highest privilege · Root|最高権限 · Root
天|Days|日
小时|Hours|時間
分钟|Minutes|分
创建已锁定|Creation locked|作成不可
需要管理员权限才能创建账号。|An administrator is required to create accounts.|アカウントの作成には管理者権限が必要です。
只有 Root 可以创建管理员。|Only Root can create administrator accounts.|管理者アカウントを作成できるのは Root のみです。
只有 Root 可以调整管理员权限。|Only Root can change administrator privileges.|管理者権限を変更できるのは Root のみです。
管理员权限|Administrator privileges|管理者権限
删除账号会立即撤销所有登录会话。|Deleting the account immediately revokes all of its sessions.|アカウントを削除すると、すべてのセッションが直ちに無効になります。
第一步：核对账号|Step 1: Review the account|手順 1：アカウントを確認
第二步：确认永久删除|Step 2: Confirm permanent deletion|手順 2：完全削除を確認
继续删除|Continue with deletion|削除手順を続ける
确认删除账号|Confirm account deletion|アカウント削除を確定
再次确认后将永久删除此账号。拥有房间或正在托管的账号不能删除。|Confirm again to permanently delete this account. Accounts that own or are hosting a room cannot be deleted.|再確認するとこのアカウントを完全に削除します。ルームの所有者やホストは削除できません。
账号已删除|Account deleted|アカウントを削除しました
管理账号|Manage account|アカウントを管理
账号封禁|Account suspension|アカウント停止
当前账号可登录。|This account can sign in.|このアカウントはログインできます。
保存账号设置|Save account settings|アカウント設定を保存
服务器账号状态已变更，Aetherloom 已将你退出登录。|Your server account status changed, and Aetherloom has signed you out.|サーバーのアカウント状態が変更されたため、Aetherloom からログアウトしました。
知道了|OK|閉じる
注册软件账号|Create an Aetherloom account|アカウントを登録
注册账号|Create account|アカウントを作成
注册成功，请登录|Account created. Sign in to continue.|登録が完了しました。ログインしてください。
确认密码|Confirm password|パスワード確認
请再次输入密码|Re-enter your password|パスワードを再入力
两次密码输入不一致|Passwords do not match.|パスワードが一致しません。
账号名称已存在|This username is taken.|このユーザー名は使用済みです。
选择头像|Choose an avatar|アバターを選択
授权码|Invitation code|招待コード
注册授权码|Registration codes|登録用招待コード
10 位字母和数字，区分大小写|10 letters and digits, case-sensitive|大文字と小文字を区別する英数字10文字
请输入 10 位授权码|Enter a 10-character invitation code.|10文字の招待コードを入力してください。
授权码无效、已过期或次数已用尽|This code is invalid, expired or fully used.|このコードは無効、期限切れ、または使用済みです。
注册尝试过多，请一分钟后重试|Too many attempts. Try again in one minute.|登録試行が多すぎます。1分後に再試行してください。
授权码权限|Invitation permissions|招待コードの権限
可用次数|Allowed uses|使用可能回数
剩余次数|Uses left|残り回数
有效期|Validity|有効期間
永久有效|No expiry|無期限
备注|Note|メモ
选填|Optional|任意
时|h|時間
分|min|分
生成授权码|Generate code|コードを発行
创建后不可修改。需要调整时，请删除后重新生成。|Codes are fixed once issued. Delete and reissue to make changes.|発行後は変更できません。変更する場合は削除して再発行してください。
活动中的授权码|Active codes|有効な招待コード
有效期须在 1 分钟至 36500 天之间|Choose 1 minute to 36,500 days.|1分から36500日の間で設定してください。
授权码已生成|Invitation code generated.|招待コードを発行しました。
删除授权码？|Delete this code?|このコードを削除しますか？
删除后立即失效，已注册的账号仍可使用。|The code will immediately expire. Existing accounts remain active.|コードは直ちに無効になります。登録済みのアカウントは引き続き使用できます。
确认删除|Confirm deletion|削除を確定
复制授权码|Copy invitation code|招待コードをコピー
复制失败，请手动复制|Copy failed. Select and copy the code manually.|コピーできませんでした。手動でコピーしてください。
剩余创建次数|Codes left to create|残り発行回数
无权限|No permission|権限なし
授权码已隐藏|Code hidden|コードは非表示です
暂无活动授权码|No active codes|有効な招待コードはありません
全部可见|View all|すべて表示
部分可见|View selected|一部を表示
可见|View|閲覧
可操作|Manage|操作
管理全部|Manage all|すべて管理
限次创建|Limited creation|発行回数制限
全选|Select all|すべて選択
全不选|Clear all|すべて解除
隐藏授权码入口。|Hide invitation tools.|招待コードの機能を非表示にします。
仅显示已勾选的码值，其余授权码仍展示基本信息。新增码默认遮挡。|Only selected codes are revealed. Details remain visible for other codes. New codes are masked by default.|選択したコードのみ開示し、他のコードは基本情報を表示します。新しいコードは既定でマスクされます。
可查看并复制所有当前和未来的授权码。|View and copy all existing and future codes.|現在および今後のすべてのコードを表示・コピーできます。
每生成一个码消耗一次额度，仅可管理自己创建的码。|Each new code counts once. Only your own codes can be managed.|発行ごとに枠を1回消費します。自分が発行したコードのみ管理できます。
可创建、查看和删除所有授权码。|Create, view and delete all codes.|すべてのコードを発行、表示、削除できます。
保存权限|Save permissions|権限を保存
仅 Root 可分配授权码权限|Only Root can grant invitation permissions.|招待コードの権限を付与できるのは Root のみです。
仅 Root 可创建永久授权码|Only Root can issue codes without an expiry date.|無期限の登録コードを発行できるのは Root のみです。
没有创建授权码的权限|You cannot issue more codes.|コードを発行する権限がありません。
授权码权限配置无效|Invalid permission settings.|招待コードの権限設定が無効です。
授权码已失效，请刷新后重试|A selected code has expired. Refresh and retry.|選択されたコードが失効しました。更新後に再試行してください。
由【{name}】授权|Invited by {name}|【{name}】による招待
登录记录从 1.2.1 开始统计。|Login activity is recorded from version 1.2.1.|ログイン履歴はバージョン 1.2.1 から記録されます。
在线状态|Online status|オンライン状態
登录次数|Logins|ログイン回数
最后登录|Last login|最終ログイン
最后 IP|Last IP|最終 IP
创建时间|Created at|作成日時
创建者|Created by|作成者
在线|Online|オンライン
离线|Offline|オフライン
账号面板可见范围|Account directory visibility|アカウント一覧の表示範囲
基础|Basic|基本
详细|Detailed|詳細
隐藏账号页及目录接口。|Hide the account page and directory API.|アカウントページと一覧 API を非表示にします。
查看账号、角色和账号状态。|Show accounts, roles, and account status.|アカウント、役割、アカウント状態を表示します。
查看登录 IP、时间、创建者等资料。|Show login IPs, timestamps, creators and other details.|ログイン IP、日時、作成者などの詳細を表示します。
搜索账号|Search accounts|アカウントを検索
搜索账号或昵称|Search account or display name|アカウント名または表示名を検索
账号搜索结果|Account search results|アカウント検索結果
没有匹配的账号|No matching accounts|一致するアカウントがありません
注销|Delete my account|アカウントを削除
注销账号|Delete my account|アカウントを削除
继续注销|Continue account deletion|アカウント削除を続ける
确认注销账号|Confirm deleting my account|自身のアカウント削除を確定
只有普通玩家可注销自己的账号|Only players can delete their own accounts.|自分のアカウントを削除できるのは一般プレイヤーのみです。
本月剩余修改次数|Changes remaining this month|今月の残り変更回数
名字|Name|名前
本月名字已修改5次|You have already changed your name five times this month.|今月はすでに名前を5回変更しました。
本月密码已修改5次|You have already changed your password five times this month.|今月はすでにパスワードを5回変更しました。
本月头像已修改5次|You have already changed your avatar five times this month.|今月はすでにアバターを5回変更しました。
更改登录用户名|Change login username|ログインユーザー名を変更
登录用户名|Login username|ログインユーザー名
用户名和昵称共用每月名字修改次数。|The username and display name share the same monthly name allowance.|ユーザー名と表示名は毎月の名前変更回数を共有します。
保存用户名|Save username|ユーザー名を保存
用户名已更新|Username updated|ユーザー名を更新しました
密码未发生变化|The password has not changed.|パスワードに変更はありません。
用户名仅允许英文字母、数字和 !！@#￥%&*|Use English letters, digits, and !！@#￥%&* for the username.|ユーザー名には英字、数字、!！@#￥%&* が使えます。
英文字母、数字或 !！@#￥%&*|Letters, numbers or !！@#￥%&*|英字、数字、または !！@#￥%&*
6至20位|6 to 20 characters|6～20文字
密码应为6至20位|The password must contain 6 to 20 characters.|パスワードは6～20文字で入力してください。
房客游戏模式|Guest mode|ゲストモード
开放联机作弊|Allow LAN cheats|LAN チートを許可
房客按联机模式加入。关闭联机作弊后，Host 沿用世界原权限，房客无作弊权限。|The selected mode applies to guests. With LAN cheats off, the host keeps the world's permissions and guests cannot cheat.|モードはゲストに適用されます。LAN チートがオフの場合、ホストはワールドの権限を維持し、ゲストはチートを使用できません。
源实例|Source instance|元のインスタンス
待删除|Pending deletion|削除待ち
撤销删除|Restore|削除を取り消す
彻底删除|Delete forever|完全に削除
{h}小时 {m}分 {s}秒|{h}h {m}m {s}s|{h}時間 {m}分 {s}秒
新密码（留空不修改，6至20位）|New password (6–20 characters, optional)|新しいパスワード（6～20文字、任意）`;
 for (const row of rows.split("\n")) {
  const [source, en, ja] = row.split("|");
  entries.set(source, {en, ja});
 }
 const storageKey = "aetherloom-language";
 let current = "";
 let stored = "";
 try { stored = localStorage.getItem(storageKey)||""; } catch {}
 function t(value) {
  if (typeof value !== "string" || current === "zh-CN") return value;
  const key = value.trim();
  const translated = entries.get(key)?.[current];
  return translated ? value.replace(key,translated.trim()) : value;
 }
 // Capture only authored text. Player names, save names and raw logs are supplied later.
 const originals = [];
 const walker = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_TEXT);
 for (let item = walker.nextNode(); item; item = walker.nextNode()) {
  if (item.parentElement.closest("script,style")) continue;
  if (entries.has(item.nodeValue.trim())) originals.push({item, value:item.nodeValue});
 }
 for (const item of document.querySelectorAll("[placeholder],[aria-label],[title],option")) {
  if (item.tagName === "OPTION" && !item.hasAttribute("value")) item.value=item.textContent.trim();
  for (const attribute of ["placeholder","aria-label","title"]) {
   const value = item.getAttribute(attribute);
   if (value && entries.has(value.trim())) originals.push({item,attribute,value});
  }
 }
 const switches = [...document.querySelectorAll(".language-switch")];
 function set(language) {
  const next = ["zh-CN","en","ja"].includes(language) ? language : "zh-CN";
  if (current===next) return false;
  current=next;
  document.documentElement.lang=next;
  for (const {item,attribute,value} of originals) {
   if (attribute) item.setAttribute(attribute,t(value)); else item.nodeValue=t(value);
  }
  switches.forEach(select=>select.value=next);
  return true;
 }
 function remember(language) {
  set(language);
  try { localStorage.setItem(storageKey,current); } catch {}
 }
 function banNotice(detail) {
  if(detail?.code!=="account_banned")return null;
  return {
   title:t(detail.message),
   reason:detail.reason?t("封禁原因：{reason}").replace("{reason}",()=>detail.reason):"",
   expiry:detail.expires_at==null?t("账号已被永久封禁"):t("将于 {time} 解封").replace("{time}",
    new Date(detail.expires_at*1000).toLocaleString(document.documentElement.lang))
  };
 }
 window.AetherloomI18n = {t,set,remember,banNotice};
 set(stored || document.documentElement.lang);
})();
