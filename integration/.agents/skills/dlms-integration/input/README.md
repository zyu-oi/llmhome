# input 目录说明

集成 OBIS 表时，把厂家提供的协议 Excel 放到 `input/<manufacturer>/` 下（`manufacturer` 用和 `iot_sys_model.manufacturer` 一致的值，比如 `input/KAIFA/`）。

脚本会自动扫描该目录下最新的 `.xlsx` 文件；找不到目录或目录为空，会直接问你要文件路径。

这个目录不加入 `.gitignore`——是否要把厂家 Excel 提交到仓库由你自己决定（如果 Excel 涉及厂家保密协议，建议自己额外加规则忽略）。
