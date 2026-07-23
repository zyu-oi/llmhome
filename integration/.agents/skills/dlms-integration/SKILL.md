---
name: dlms-integration
description: Guides the end-to-end process of integrating a new DLMS meter/device model into the HES PostgreSQL database (tables like iot_sys_model, iot_sys_ptl_obis, iot_ar_device, iot_sys_model_config, iot_sys_ptl_profile, etc). Use this skill whenever the user wants to integrate, onboard, or add a new device/meter model or protocol table, mentions any HES table name from DBKnowledgeBase.md, asks about model_code/ptl_type/product_code/OBIS/device_type generation, or says things like "设备集成"、"型号接入"、"新增设备"、"协议表集成"、"DLMS集成"、"帮我配置一个新设备". Also use this skill when the user wants to add support for integrating a table that isn't covered yet — it walks through defining new generation rules for that table.
---

# DLMS 设备集成 Skill

## 一、这个 skill 是做什么的

引导完成一款新设备/表号接入 HES 系统的全过程：从收集设备信息，到按规则生成各张表的数据，再到写入 PostgreSQL 数据库。

集成对象是 `DBKnowledgeBase.md` 里定义的一组关联表（`iot_sys_model`、`iot_sys_ptl_obis`、`iot_ar_device` 等），一款设备的完整接入通常需要按顺序写多张表。

## 二、权威知识来源（重要）

**`references/` 目录下的文档是所有表结构、字段定义、枚举值、业务知识的唯一权威来源，本 skill 及其所有 `rules/*.md` 文档不重复抄写，只引用：**

- `DBKnowledgeBase.md`：全库通用，所有表的字段结构、枚举值、表间关系。
- `ModelConfigGuide.md`：专属 `iot_sys_model_config` 一张表的详细知识库（config_code 完整清单、安全参数模板、真实集成示例、代码来源索引、运维注意事项）。这张表规则特别复杂，单独一份参考文档管理，`rules/iot_sys_model_config.md` 只写交互流程和默认值派生逻辑，具体取值全部指向这份文档。
- `PushObisMapGuide.md`：专属 `iot_sys_ptl_obis_push_map` 一张表的详细知识库（Push 数据处理路径、四种配置模式、business_type 完整类名清单、XML 模板语法、常见问题排查）。`rules/iot_sys_ptl_obis_push_map.md` 只写判断逻辑和交互流程，具体取值/模板语法全部指向这份文档。
- `FeatureMapGuide.md`：专属 `iot_sys_feature_map` 一张表的详细知识库（换密/拉合闸/状态读取/手动注册四类典型模式、command_type 规则、param_value 格式、常见问题排查）。`rules/iot_sys_feature_map.md` 只写场景判断逻辑和交互流程，具体格式/规则全部指向这份文档。
- 以后如果某张表的知识特别复杂、通用 `DBKnowledgeBase.md` 装不下，可以照这个模式再加专属参考文档，命名成 `<表名/主题>Guide.md` 放进 `references/`，同步在这里登记一行。

- 需要枚举值/模板/示例时，现读对应参考文档的章节，现取现用。
- 参考文档有更新，`rules/*.md` 里的生成逻辑无需同步改动（除非字段的必填性/生成方式本身变了）。

## 三、目录结构

```
dlms-integration/
├── SKILL.md                     # 本文件：总调度逻辑
├── .gitignore                   # 忽略 config/*.env、output/*.sql、check/output/
├── config/
│   ├── database.env             # 标准/参考库连接信息（本地使用，已加入 .gitignore）
│   ├── database_test.env        # 测试库连接信息，用于导入SQL和运行校验工具（已加入 .gitignore）
│   ├── api_test.env             # 可选：live API 对比地址与请求参数（已加入 .gitignore）
│   └── redis_test.env           # 可选：测试 Redis 连接，用于清理设备档案缓存（已加入 .gitignore）
├── references/
│   ├── DBKnowledgeBase.md       # 全库通用字段/表结构/枚举，唯一权威来源
│   ├── ModelConfigGuide.md      # iot_sys_model_config 专属知识库（config_code详解、模板、示例），唯一权威来源
│   ├── PushObisMapGuide.md      # iot_sys_ptl_obis_push_map 专属知识库（Push路径、配置模式、business_type清单），唯一权威来源
│   └── FeatureMapGuide.md       # iot_sys_feature_map 专属知识库（四类场景模式、command_type规则、param_value格式），唯一权威来源
├── rules/                       # 每张表一份"生成规则文档"，逐步累积
│   ├── _template.md             # 新增表规则时使用的模板
│   ├── iot_sys_model.md         # ✅ 已完成
│   ├── iot_sys_ptl_obis.md      # ✅ 已完成
│   └── ...                      # 其余表按需补充
├── scripts/
│   ├── db_helpers.md            # 数据库连接/查重/写入的通用操作指引（标准库读 database.env；测试档案/校验读 database_test.env）
│   ├── obis_parsers/            # 按厂家拆分的 OBIS Excel 解析脚本
│   │   ├── README.md            # 厂家 → 脚本的路由规则，多脚本时的判别方式
│   │   └── kaifa.py             # ✅ KAIFA 厂家解析脚本
│   └── check/                   # 配置校验工具（独立 CLI，不依赖 skill 目录或数据库连接以外的任何东西）
│       ├── iot_config_check.py
│       └── README.md            # 工具的详细用法说明（参数、live API对比、输出格式）
├── input/                       # 集成人员放置厂家协议 Excel 的地方（input/<厂家>/xxx.xlsx）
└── output/                      # 生成的 SQL 存档（部分表只生成不执行，见 db_helpers.md 第四节）
```

## 四、集成表清单与状态

以下顺序按**实际实现顺序**排列（先做完的排前面），不是理论依赖顺序——想看依赖关系直接看每行的「依赖」列即可。

| 顺序 | 表名 | 依赖 | 规则文档状态 |
|---|---|---|---|
| 1 | `iot_sys_model` | 无 | ✅ `rules/iot_sys_model.md` |
| 2 | `iot_sys_ptl_obis` | 依赖 `iot_sys_model.ptl_type`、`manufacturer` | ✅ `rules/iot_sys_ptl_obis.md` |
| 3 | `iot_sys_ptl_profile` | 依赖 `iot_sys_model.model_code`、`product_code` | ✅ `rules/iot_sys_ptl_profile.md` |
| 4 | `iot_sys_ptl_profile_detail` | 依赖 `iot_sys_ptl_profile.profile_id` | ✅ `rules/iot_sys_ptl_profile.md`（同一文档） |
| 5 | `iot_sys_ptl_profile_event_code` | 依赖 `iot_sys_ptl_profile_detail`（事件曲线的捕获对象） | ✅ `rules/iot_sys_ptl_profile.md`（同一文档） |
| 6 | `iot_sys_ptl_uom` | 无 | ℹ️ 自动导出（见第七节） |
| 7 | `iot_sys_model_config` | 依赖 `iot_sys_model.model_code`、`device_type` | ✅ `rules/iot_sys_model_config.md` |
| 8 | `iot_sys_feature_map` | 依赖 `iot_sys_model.model_code`；register_id依赖`iot_sys_ptl_obis` | ✅ `rules/iot_sys_feature_map.md` |
| 9 | `iot_sys_ptl_obis_push_map` | 依赖 `iot_sys_model.model_code`；模式C依赖报文结构信息 | ✅ `rules/iot_sys_ptl_obis_push_map.md` |
| 10 | `iot_ar_device` | 依赖 `iot_sys_model.model_code` / `product_code` | ✅ `rules/iot_ar_device.md` |
| 11 | `iot_ar_device_client` | 依赖 `iot_ar_device.device_no` | ✅ `rules/iot_ar_device_client.md` |
| 12 | `iot_sys_ptl_profile_wrapper` / `_relation` | 依赖 `iot_ar_device.product_code` | ⬜ 待定义 |

> 每完成一张表的规则设计，把这张表的状态从 ⬜ 改成 ✅，并在「规则文档状态」列填上对应文件名。这个表格就是整个 skill 的进度看板（哪张表已经有规则可以直接执行），**不是"下一步该做哪张表"的执行顺序**——判断下一步做什么见第五节。

## 五、工作流程（Claude 每次被触发时按这个逻辑走）

1. **识别用户想做什么**：
   - **用户什么具体指令都没给，只是触发了一下 skill**（比如直接输入 `/dlms-integration`、或者只说"你好"/"开始"这种没有实质内容的话）→ **不要**直接跳到"列出全部表选一个"的界面，也不要把 `iot_sys_model` 混进"其他已有规则的表"这种大杂烩选项里。优先问顶层意图，用 `AskUserQuestion`：
     ```
     选项：接入一个全新设备（从 iot_sys_model 开始）/ 处理某张具体的表 / 查看当前所有表的规则状态
     ```
     选"接入全新设备" → 直接进 `iot_sys_model` 流程（不用再选表）。选"处理某张具体的表" → 才进入第四节的表格供选择。选"查看状态" → 展示第四节的进度看板即可，不用追问下一步做什么。
   - 用户点名了具体表（如"集成 iot_sys_ptl_obis"）→ 直接定位到该表。
   - 用户说"继续集成"/"下一步"（没点名表）→ **不要**machine按第四节表格的编号顺序硬选。优先级：
     a. 本次会话里刚讨论/刚定义完规则文档的表，如果它依赖已满足 → 优先建议这张。
     b. 没有明显会话上下文时，把**所有依赖已满足、且规则文档状态为 ✅** 的表列出来，问用户要做哪张（选项 ≤4 用 `AskUserQuestion`，更多就直接列出来打字选）。
     c. 只有当以上都没有（现存 ✅ 表全部做完/都不适用）时，才参考第四节的编号顺序，从依赖已满足的 ⬜ 表里挑一张，进入「新增表规则」访谈流程。
   - 用户说"我要接入一个新设备"（没点名具体表）→ 如果 `iot_sys_model` 还没做过这款设备，先做 `iot_sys_model`；已经做过，按上面"继续集成"的逻辑处理。
   - **第四节的编号顺序只是参考依赖关系的辅助信息，不代表执行优先级**——规则文档状态是 ✅ 但编号靠后的表，应该优先于编号靠前但还是 ⬜ 的表。
   - **`iot_sys_model` 永远是"接入全新设备"的天然入口**，不管它在第四节表格里编号是几、状态是不是 ✅，任何"从头开始"的意图都应该先想到它，不要把它和其他已完成规则的表混在同一个选项里。

2. **查 `rules/` 目录是否已有该表的规则文档**：
   - **有** → 读取该文档，按里面定义的「集成人员需提供字段 / 自动生成字段 / 唯一性校验 / 生成算法 / 交互流程 / SQL 模板」执行。执行时同步读取 `references/DBKnowledgeBase.md` 里这张表的字段定义和相关枚举。
   - **没有** → 进入「新增表规则」访谈流程（见第六节），先产出 `rules/<table_name>.md`，再执行。

3. **执行时的数据库操作**：按 `scripts/db_helpers.md` 里的方式连接和操作数据库，不把连接信息明文写进任何会被提交到仓库的文件。

4. **执行完一张表后**：
   - 按第一节新的判断逻辑，询问用户是否要连着做下一张（优先规则文档已 ✅ 且依赖已满足的表，不是编号顺序上的下一个）。
   - 更新第四节的状态表（如果规则文档是新建的）。

5. **自动导出 `iot_sys_ptl_uom`（集成收尾时自动执行）**：当用户表示本轮集成完成、或进入导入测试库阶段时，自动从标准数据库导出 `iot_sys_ptl_uom` 全量数据到 `output/iot_sys_ptl_uom.sql`。这个操作对用户透明，不需要确认，导出完成后简单汇报即可。详见第七节"关于 `iot_sys_ptl_uom` 表的特殊处理"。

## 六、新增表规则时的访谈流程

当某张表还没有 `rules/<table_name>.md` 时，先用 `rules/_template.md` 作为骨架，通过访谈把它填完，产出后再执行集成。访谈至少要问清楚以下问题（参考 `iot_sys_model.md` 是怎么做出来的）：

1. 这张表哪些字段需要**集成人员手工提供**？哪些可以**自动生成/推导**？
2. 自动生成的字段，生成算法是什么？（自增、拼接、随机+查重，还是别的）
3. 唯一性校验：哪些字段需要保证唯一？校验失败怎么处理（阻断 / 提示不阻断）？
4. 有没有格式规则（比如固定前缀、固定长度）？如果格式规则不明显，直接问用户，不要凭空猜测编码含义。
5. 这张表和已完成的表之间有没有外键式的依赖（比如要先有 `ptl_type` 才能填这张表）？
6. 有没有需要引用 `DBKnowledgeBase.md` 里"已知 xxx_code"这类参考表的字段（比如 `iot_sys_model_config` 的 `config_code`）？

访谈完成后，产出的 `rules/<table_name>.md` 结构要和 `rules/_template.md` 保持一致，方便以后统一维护。

## 七、导入测试库与配置校验流程

这是生成阶段之后的后续流程，但要拆成两个明确阶段：

- **阶段 A：导入测试库**。只负责把用户选择的 `output/*.sql` 导入 `config/database_test.env` 指向的测试库。
- **阶段 B：配置校验**。只有阶段 A 全部成功后，用户明确选择继续校验，才运行 `scripts/check/iot_config_check.py`。

触发方式：
- 用户说"导入测试库"/"导入 SQL" → 只执行阶段 A，导入成功后询问是否继续校验。
- 用户说"校验一下配置"/"跑个 check" → 如果 SQL 还没导入，先提示需要完成阶段 A；如果已导入，再执行阶段 B。

**关键前提**：`config/database_test.env` 是**测试库**，`config/database.env` 是**标准/参考库**（生成阶段查 OBIS 标准映射用的那个），两者地址不同，这个阶段的导入和校验**只用 `database_test.env`**，不要接错。

### 关于 `iot_sys_ptl_uom` 表的特殊处理

`iot_sys_ptl_uom` 是量纲显示配置表，存储 DLMS 单位到系统显示单位的映射（如 `unit=30` → `Wh`）。这张表的数据是**全量通用的**，不随设备型号变化，标准数据库中已有完整数据。

**自动导出逻辑**：在生成阶段完成后（任何设备集成时），自动从标准数据库（`config/database.env`）导出 `iot_sys_ptl_uom` 全量数据到 `output/iot_sys_ptl_uom.sql`。这个过程对用户透明，不需要用户有任何操作或确认。

**导出命令**：
```bash
set -a; source config/database.env; set +a
PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
  -c "COPY (SELECT * FROM iot_sys_ptl_uom) TO STDOUT WITH CSV HEADER" \
  > output/iot_sys_ptl_uom_raw.csv
```
然后用脚本将 CSV 转换为 DELETE + INSERT 的 SQL 格式。

**导入测试库时的处理**：`iot_sys_ptl_uom` **默认不导入测试库**，因为测试库通常已有完整数据。只有当测试库确认缺少该表数据时，才手动导入。

**校验时的处理**：`iot_config_check.py` 检查到 `unit` 差异时，如果测试库已有 `iot_sys_ptl_uom` 数据，会自动关联查询显示单位信息；如果缺少数据，会提示需要补充。

### 流程

### 阶段 A：导入测试库

1. **直接使用已有配置文件**：不询问数据库连接信息，直接读取 `config/database_test.env`。如果连接失败，报错并提示用户检查该文件配置是否正确。

2. **配置设备档案**：校验工具支持 `--device-no`（需要 `iot_ar_device` 里有记录）或直接 `--product-code`+`--ptl-type`（不需要设备档案）两种目标解析方式。**优先走设备档案模式**，更接近真实场景——如果 `iot_ar_device` 还没跑过，先按 `rules/iot_ar_device.md` 走一遍；如果 `iot_ar_device_client` 还没跑过，继续按 `rules/iot_ar_device_client.md` **完整走交互流程**（展示默认 1 客户端配置摘要 → `AskUserQuestion` 确认 → 用户确认后才生成 SQL）。**禁止**因"全是默认值"而跳过摘要和确认直接写 `output/`。设备档案相关表只用于测试校验阶段，所有查重/自增/导入都必须使用 `config/database_test.env`，不要连 `config/database.env` 标准库。

3. **选择要导入的 SQL 文件**：列出 `output/` 下已生成的 `.sql` 文件，问用户这次要导入哪些（选项 ≤4 用 `AskUserQuestion`，更多直接列出来选）。如果用户选择"全部导入"，必须包含本轮设备对应的 `iot_sys_model_<model_code>_*.sql`，不要因为它在生成阶段可能已经写入过 `config/database.env` 标准/参考库就跳过。测试库是独立环境，`iot_config_check.py --device-no` 会通过 `iot_ar_device.model_code -> iot_sys_model` 解析 `product_code`、`model_code`、`ptl_type`，所以测试库也必须有 `iot_sys_model` 记录。**注意**：`iot_sys_ptl_uom` 虽然会自动导出到 `output/`，但默认不导入测试库（见第七节"关于 `iot_sys_ptl_uom` 表的特殊处理"）。

4. **导入执行**：用 `psql`，连接参数来自 `config/database_test.env`：
   ```bash
   set -a; source config/database_test.env; set +a
   PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -f output/<文件名>.sql
   ```
   按依赖顺序导入，每导入一个文件检查有没有报错，报错就停下来展示，不要继续往下导。推荐顺序：
   ```
   1. iot_sys_model
   2. iot_sys_model_config
   3. iot_sys_ptl_obis
   4. iot_sys_ptl_profile / iot_sys_ptl_profile_detail / iot_sys_ptl_profile_event_code
   5. iot_sys_feature_map / iot_sys_ptl_obis_push_map
   6. iot_ar_device
   7. iot_ar_device_client
   ```

5. **清理 Redis 设备档案缓存（导入设备档案后必须做）**：如果本次导入包含 `iot_ar_device` 或 `iot_ar_device_client`，需要清理对应设备号的 Redis 设备档案缓存，否则 Redis 中已有旧档案时，即使修改了数据库并重启服务也可能仍读到旧数据。缓存 key 格式：
   ```
   h:iotd:<device_no>
   ```

   连接信息读取 `config/redis_test.env`。导入设备档案后，Claude 应尝试自动清理该 key；清理成功就提示“已清理 Redis 档案缓存（删除 key=...）”；清理失败就提示用户手动删除 `h:iotd:<device_no>`。

6. **导入阶段收尾**：用户选择的 SQL 文件全部成功导入、且需要清理的 Redis key 已处理后，停止导入阶段，汇报成功导入的文件清单、测试库目标、Redis 清理结果。汇报时必须提醒用户：**测试库数据已经写入，但 HES 相关服务通常会缓存配置；要让新导入的 model/model_config/OBIS/profile/device 档案在真实读取或 API 校验中生效，需要清理 Redis 设备档案缓存并重启 HES 相关服务（至少 kfccore / HesTaskGenerateService，涉及 API 读取时还要重启 HesApi，具体按部署命名为准）或确认当前环境有缓存刷新机制。**然后必须用 `AskUserQuestion` 询问是否进入校验阶段：
   ```
   选项：继续运行配置校验 / 暂不校验
   ```
   选"暂不校验"就结束本轮，不要继续跑 `iot_config_check.py`。只有选"继续运行配置校验"才进入阶段 B。

### 阶段 B：配置校验

7. **选择校验模式**：进入校验阶段时，不要默认直接跑 live API 对比。先用 `AskUserQuestion` 让用户选择校验模式：
   ```
   选项：先做DB静态检查（推荐） / 读取真实表数据并与DB配置对比 / 取消校验
   ```
   - 选"先做DB静态检查（推荐）"：只运行 DB 静态检查，不传 `--api-config`，不读取真实表/API 数据。
   - 选"读取真实表数据并与DB配置对比"：进入第 7 步确认 live API 配置，然后运行带 `--api-config` 的校验。
   - 选"取消校验"：停止在阶段 B，不运行 `iot_config_check.py`。

8. **确认是否做 live API 对比（可选）**：只有用户选择"读取真实表数据并与DB配置对比"时才执行这一步。直接读取 `config/api_test.env`，如果文件不存在或配置不完整，再询问用户要 API 地址和模式，写进这个文件（已加入 `.gitignore`）：
   - 标准模式：`API_MODE=request-message`、`REQUEST_URL=http://.../api/v1/Request/RequestMessage`，可选 `API_DEVICE_TYPE`/`API_SOURCE`/`BUSINESS_TYPE`/`CLIENT_ID`/`ACCESS_SELECTOR`/`TIMEOUT`
   - 旧 GET 模板：`API_MODE=get-template`、`GET_COMMON_TEMPLATE=http://...{device_no}...{obis}...`

9. **运行校验工具**（`scripts/check/iot_config_check.py`，具体参数见 `scripts/check/README.md`）：
   ```bash
   python scripts/check/iot_config_check.py --config config/database_test.env --device-no <设备编号> --output-dir check/output/<设备编号>
   ```
   DB 静态检查只使用上面的命令。如果做真实表/API 数据对比，在命令里追加：
   ```bash
   --api-config config/api_test.env
   ```
   **命令执行超时（Claude Code shell）**：API 对比会逐条调真实设备接口，整体耗时可能远超 DB 静态检查。运行 `iot_config_check.py` 时：
   - **DB 静态检查**（无 `--api-config`）：`block_until_ms` 默认 **120000**（2 分钟）即可。
   - **API 对比校验**（带 `--api-config`）：`block_until_ms` 默认 **600000**（**10 分钟**）。不要用 5 分钟（300000）作为默认值。
   - 若 10 分钟内命令仍未结束、shell 返回超时：用 `AskUserQuestion` 询问用户如何处理：
     ```
     选项：重试（增加超时到15分钟） / 跳过API对比，结束校验 / 取消
     ```
     选"重试"时用 `block_until_ms: 900000`（15 分钟）重新跑同一条命令；仍超时再继续问是否加到 20 分钟或跳过。
   - `api_test.env` 里的 `TIMEOUT=30` 是**单次 HTTP 请求**超时（秒），与上述 shell 整体等待时间不是一回事，不要混用。
   本机可能有不止一个 Python 解释器，缺依赖包（`psycopg2`/`requests`）就换一个试，不要把某个解释器路径写死进 skill 文件（这一点之前讨论过，写死路径违背 skill 要能给别人用的原则）。

10. **读取并展示结果**：优先读 `result.json` 里的 `status`/`summary`/`issues`，不要把整份 `report.md` 糊给用户看：
   - `status = PASS` → 简单汇报"校验通过，errors=0，warnings=N"。
   - `status = FAIL` → 把 `issues` 按 `severity`（error 优先）列出来，每条带 `check`/`entity`/`message`/`expected`/`actual`，简洁展示。
   - 如果这次是 DB 静态检查且 `status = PASS`，必须再用 `AskUserQuestion` 询问是否继续做真实表/API 数据对比：
     ```
     选项：继续读取真实表数据对比 / 到此为止
     ```
     选"继续读取真实表数据对比"才回到第 7 步；选"到此为止"就结束。

11. **按结果定位修复**：`issues[].check` 能提示是哪块的问题——`capture` 对应 `iot_sys_ptl_profile_detail`/`iot_sys_ptl_obis` 的捕获对象关联，`datatype` 对应 `iot_sys_ptl_obis.data_type_int`，`uom` 对应 `iot_sys_ptl_obis` 的 scaler/unit 或 `iot_sys_ptl_uom` 缺配置。对照 `entity` 里的具体值，回去改 `output/` 对应表的 SQL（改这一条记录，不是整个文件重新生成）；如果问题指向还没做的表（比如 `iot_sys_ptl_uom`），提示用户需要先补上。

    **重要：真实表/API 数据对比后的修复流程**（适用于 `--api-config` 模式下的 unit/scalar/data_type 差异）：
    - **先列差异，不自动修复**：把 API 返回值与 DB 配置值的差异逐条列出（register_id、obis、字段名、DB 值、API 值），让用户确认哪些需要修改、哪些可以忽略。
    - **先改本地 SQL，不直接改库**：用户确认要修改的条目后，先修改 `output/` 目录下对应的 SQL 文件（用 DELETE+INSERT 重新生成该条记录），**禁止用 UPDATE SQL 直接修改测试库**——所有对 `iot_sys_ptl_obis` 的修改必须通过重新导入 SQL 文件的方式同步到测试库。
    - **重新导入后询问是否再次校验**：SQL 文件修改完成并重新导入测试库后，必须用 `AskUserQuestion` 询问用户是否再次全量运行一次 check（推荐先静态检查，通过后再做 API 对比）。

    - 如果 `capture` 问题提示捕获对象匹配到的 `iot_sys_ptl_obis.register_id` 使用了 `class_obis_registerType_index` 这类长 `register_code` 格式（如 `3_1.0.1.8.0.255_0_2`），必须把问题逐条列给用户，让用户依次提供/确认短码形式的 `iot_sys_ptl_obis.register_id`（如 `0300`、`TCAP`），然后修改对应 `iot_sys_ptl_obis` SQL。全部短码修复完成后，必须询问用户：是否将这些短码形式的 `iot_sys_ptl_obis` SQL 导入 `config/database.env` 指向的标准/参考库，作为以后生成和校验的标准数据；用户确认后才按 `scripts/db_helpers.md` 的标准库写入流程执行。

12. **重新导入 + 重新校验，循环**：改完对应 SQL，先回到阶段 A 只重新导入改过的文件；如果改动涉及设备档案，同样要清理 Redis 设备档案缓存。导入成功后**必须用 `AskUserQuestion` 询问是否继续校验**（不要假设用户想立即重跑）。用户确认后才回到阶段 B，并重新选择校验模式。推荐顺序仍然是先静态检查，静态通过后再做真实表/API 数据对比，直到 `status = PASS` 或用户主动决定到此为止（有些 warning 本来就可以接受，不用死磕到零警告）。

---

## 八、注意事项

- **配置文件使用规则**（直接读取，不询问用户）：
  - `config/database.env`：**标准/参考库**，仅用于生成阶段查 OBIS 标准映射、导出 `iot_sys_ptl_uom`。如果连接失败，报错提示用户检查该文件。
  - `config/database_test.env`：**测试库**，用于导入 SQL、运行配置校验、设备档案表（`iot_ar_device` / `iot_ar_device_client`）的查重/自增。如果连接失败，报错提示用户检查该文件。
  - `config/api_test.env`：可选，仅用于 live API 数据对比校验。
  - `config/redis_test.env`：可选，仅用于导入/修改设备档案后清理 Redis 缓存。
  - **所有本地配置文件已加入 `.gitignore`，不会提交到代码仓库。**
- **不要在 rules/*.md 里重抄 DBKnowledgeBase.md 的字段表/枚举表**，只写"引用第几节"，保持单一数据源。
- 每张表的规则文档独立成文件，SKILL.md 本身保持精简（作为总调度入口），避免整个 skill 因为表数量增多而膨胀到无法维护。
- 写库前依然先把 `INSERT` 语句亮给用户确认（见 `scripts/db_helpers.md` 第四节），这一步不是为了"安全"，纯粹是为了防止生成的数据本身有问题却已经落库不好回滚。
- **交互体验原则（适用于所有表，不止 iot_sys_model）**：一次只问一个字段。**优先用 Claude Code 原生的 `AskUserQuestion` 工具**（渲染成上下键选择器，不用打字），但它每个问题最多 4 个选项、每次调用最多 4 个问题、自带一个"其他"手打选项。所以：≤4 个值的枚举，全部塞进选择器；>4 个值的枚举，选择器只放最常见的几个 + 一个"其他"兜底，选了"其他"再退化成紧凑网格文字列表（不用竖排 markdown 长表格）手动选。自由文本字段（如 model_code）没有可选值，直接普通文字提示，不套用选择器。**当某一步存在多个可选配置/可选字段时，先把全部可选项和适用场景列出来，再用 `AskUserQuestion` 提供 `全部跳过` 选项；如果用户要填写，直接使用工具自带的"其他"手打入口输入 `key=value`（或按该表规则输入多条配置），不要再多问一轮"是否要输入"。**具体范例见 `rules/iot_sys_model.md` 第四节。
