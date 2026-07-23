# 数据库操作通用指引

给所有 `rules/*.md` 里"执行时"这一步统一使用，避免每张表各写一套连接逻辑。

## 一、连接信息：按场景选择 env 文件

**直接读取配置文件，不询问用户连接信息。连接失败时才报错提示用户检查对应文件。**

### 配置文件用途说明

| 配置文件 | 用途 | 使用场景 |
|---------|------|---------|
| `config/database.env` | 标准/参考库 | 生成阶段查 OBIS 标准映射、导出 `iot_sys_ptl_uom` |
| `config/database_test.env` | 测试库 | 导入 SQL、运行配置校验、设备档案表查重/自增 |
| `config/api_test.env` | Live API 对比（可选） | 仅用于真实表/API 数据对比校验 |
| `config/redis_test.env` | Redis 缓存（可选） | 导入/修改设备档案后清理缓存 |

### config/database.env 示例

标准/参考库连接信息，生成阶段查 OBIS 标准映射时使用：

```
DB_HOST=10.32.233.10
DB_PORT=5437
DB_NAME=iot_coffee
DB_USER=empower
DB_PASSWORD=empower
```

执行数据库操作前，在 bash 里 source 一下就能直接用：

```bash
set -a
source config/database.env
set +a
```

之后 `$DB_HOST` / `$DB_PORT` / `$DB_NAME` / `$DB_USER` / `$DB_PASSWORD` 都能直接取到值，不用额外解析。

已加入 `.gitignore`，不会被提交到代码仓库；如果这个目录以后要共享给团队或推公共仓库，记得确认一下这条规则还在。

### config/database_test.env 示例

测试库连接信息，导入测试 SQL、运行配置校验、生成/查重 `iot_ar_device` 和 `iot_ar_device_client` 测试档案时使用。

```
DB_HOST=10.32.233.10
DB_PORT=5437
DB_NAME=ami_iot
DB_USER=empower_iot
DB_PASSWORD=empower_iot
DB_SCHEMA=empower_iot
```

导入和校验是两个阶段：先导入用户选择的 SQL，全部成功后再询问用户是否运行校验工具，不要导入成功后自动开始校验。

测试 SQL 全部成功导入后，如果导入内容包含 `iot_ar_device` 或 `iot_ar_device_client`，必须先清理 Redis 设备档案缓存 key `h:iotd:<device_no>`。Redis 连接信息放在 `config/redis_test.env`，示例命令：
```bash
set -a; source config/redis_test.env; set +a
redis-cli --no-auth-warning -h "$REDIS_HOST" -p "$REDIS_PORT" -a "$REDIS_PASSWORD" -n "$REDIS_DB" DEL "h:iotd:<设备号>"
```
清理 Redis 后，还必须提醒用户重启 HES 相关服务或确认缓存刷新机制；否则新导入的型号、配置、OBIS、曲线、设备档案可能仍未被运行中的服务加载，后续 live API/真实读取校验会读到旧配置。

### 连接失败处理

如果 `psql` 连接失败，直接报错并提示用户检查对应的 `.env` 文件配置是否正确（host/port/dbname/user/password）。**不要询问用户连接信息，不要尝试修改配置文件。**

## 二、连接方式：psql

```bash
set -a; source config/database.env; set +a
PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c "SQL语句"
```

或执行 `.sql` 文件：

```bash
PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -f path/to/file.sql
```

Windows 环境下如果 `psql` 不在 PATH 里，用完整路径：`"C:\Program Files\PostgreSQL\17\bin\psql.exe"`。

## 三、常用查询模式

**查最大值（用于自增字段，如 model_id）：**
```sql
SELECT COALESCE(MAX(model_id), 9999) + 1 AS next_id FROM iot_sys_model;
```
（各表起始值以对应 `rules/*.md` 里写的为准，这里 9999 只是让首次结果落在 10000 的示例写法。）

**查重（用于唯一性校验，如 ptl_type）：**
```sql
SELECT 1 FROM iot_sys_model WHERE ptl_type = '04XXXXXX' LIMIT 1;
```
无返回行 = 不存在 = 可用；有返回行 = 冲突，需要重新生成。

## 四、写入方式：分两种模式，具体哪种以各表 rules/*.md 为准

不是所有表都要真的写进 `config/database.env` 指向的这个库——这个库对某些表（比如 `iot_sys_ptl_obis`）存的是**标准参考数据**，不是待集成设备的目标库，生成的 SQL 是要交给别的项目/环境去跑的，不能在这里执行。所以每张表的 rules 文档必须写明属于哪种模式：

- **模式 A：生成并执行写入**（适用于当前连接的库确实是目标库的表，比如 `iot_sys_model`）
  先把完整的 `INSERT` 语句展示出来，用户确认无误后再用 `psql` 执行写入，避免生成错误数据直接落库难以撤销。
- **模式 B：只生成文件，不执行**（适用于当前库只是参考库、不是目标库的表，比如 `iot_sys_ptl_obis`）
  生成完 SQL 直接写入 `output/` 目录即可，不连接执行。展示的是文件路径和统计信息（比如"生成了 N 条 INSERT"），不是逐条确认。

涉及多条 INSERT 时（不管模式 A 还是 B），都要包在一个事务里（`BEGIN; ... COMMIT;`），任何一条失败就整体回滚。

### 四.0、测试库设备档案例外

`iot_ar_device`、`iot_ar_device_client` 是「导入测试库与配置校验流程」里的业务档案表，标准/参考库通常没有这些表。生成这两张表 SQL 时，如果需要查重或生成自增 ID，必须读取 `config/database_test.env` 连接测试库；导入执行也必须使用 `config/database_test.env`。不要用 `config/database.env` 查询或写入这两张表。

导入测试库时，`iot_sys_model` 也必须导入测试库。生成阶段的 `iot_sys_model` 可能已经写入 `config/database.env` 指向的标准/参考库，但这不能代表测试库已有同一条记录。只要本轮校验要走 `--device-no`，测试库就需要同时具备 `iot_ar_device` 和对应 `iot_sys_model`，否则校验工具无法通过 `model_code` 解析 `product_code/ptl_type`。

## 四.1、SQL 格式：必须可重复执行（幂等）+ 每条语句单行

**这是硬性格式要求，所有表的 SQL 生成都要遵守：**

- **每一条 INSERT 前面必须先写对应的 DELETE**，按该表主键（见 `DBKnowledgeBase.md` 每张表的"主键"定义）匹配删除，再插入新值。这样脚本可以重复跑：改完数据源重新生成、重新执行，不会因为主键冲突报错，也不会留下脏数据。
  ```sql
  DELETE FROM <table> WHERE <主键字段1> = 'xxx' AND <主键字段2> = 'yyy';
  INSERT INTO <table> (...) VALUES (...);
  ```
- **每条语句（无论 DELETE 还是 INSERT）都写成单行**，不要跨行折行。方便 `grep`/`diff`/人工扫读，也是 `scripts/obis_parsers/kaifa.py` 里已经在用的写法，其他表和其他厂家脚本都照这个来。

## 五、生成的 SQL 一律归档到 output/

不管是模式 A 还是模式 B，只要生成过 SQL，就要在 `output/` 下存一份，文件名建议 `<表名>_<关键标识（如 model_code/ptl_type）>_<日期>.sql`，方便以后翻出来复用或者查历史、或者交给其他人执行。模式 A 是"执行完之后顺手存一份"，模式 B 是"生成的唯一产物就是这份文件"。已加入 `.gitignore`，不会被提交。

## 六、Python 脚本里的只读查询：可以用 psycopg2 直连

模式 A 里"先出 SQL 人工确认"的原则，针对的是**写库**操作。像 `scripts/obis_parsers/*.py` 里查 `iot_sys_ptl_obis` 标准映射这种**只读查询**，不涉及数据变更，直接在 Python 里用 `psycopg2` 连接（读取 `config/database.env`）现查现用即可，不用生成 SQL 文件走人工确认那一步。

依赖：`pip install psycopg2-binary --break-system-packages`（如果本地还没装）。
