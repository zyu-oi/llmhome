# OBIS 解析脚本路由说明

这个目录下存放厂家 Excel（Object Model）解析脚本。脚本只按厂家管理：`routes.json` 维护 `manufacturer -> 脚本列表` 的映射关系。**不要根据文件名、sheet 名或表头结构自动猜脚本**；如果一个厂家有多个脚本，就让用户选择要用哪一个，管理起来更直观。

## 一、路由清单

`routes.json` 是机器可读的脚本映射表，记录每个厂家可用的脚本：

| manufacturer | 脚本 | 说明 | 额外环境变量 |
|---|---|---|---|
| KAIFA | `kaifa.py` | KAIFA legacy Object Model1 parser | 读取 `config/database.env` 做标准映射查询 |
| KAIFA | `kaifa_leopard.py` | KAIFA Leopard / IDIS DLMS Object Model parser | 读取 `config/database.env` 做标准映射查询 |

路由逻辑：拿到 `manufacturer` 后读取 `routes.json`。如果该厂家只有一个脚本，直接使用并告知用户；如果有多个脚本，用 `request_user_input` 列出脚本名和说明，让用户选择。不要自动猜测用户想用哪个脚本。

## 二、同厂家多套脚本时怎么办

同厂家多套脚本用 `<manufacturer>_<variant>.py` 命名，比如：

```
kaifa_leopard.py
kaifa_object_model1.py
```

新增脚本时必须同步更新 `routes.json`，写清楚脚本名、用途说明和必需环境变量。不要在映射里维护复杂判别规则；选择权交给用户。

## 三、目录组织建议

当前脚本数量少，保持平铺文件 + `routes.json` 最容易维护。等某个厂家积累很多脚本、测试样例或专属辅助文件时，可以再拆成子目录：

```
obis_parsers/
  routes.json
  kaifa/
    leopard.py
    object_model1.py
```

拆目录时仍保留 `routes.json` 作为唯一入口，里面继续维护厂家到脚本列表的映射，避免调用方需要猜目录结构。

## 四、新增厂家脚本时

1. 新增 `<manufacturer>.py` 或 `<manufacturer>_<variant>.py`，参考现有脚本的环境变量约定和 DELETE+INSERT 生成逻辑。
2. 在 `routes.json` 里补映射，至少写 `script`、`description`、`required_env`。
3. 在本 README 的路由清单里补一行，方便人读。
4. 不需要改 `SKILL.md`；执行规则统一读取 `routes.json`。
