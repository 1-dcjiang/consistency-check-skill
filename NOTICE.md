# NOTICE

本项目的“同一对象不同值先待确认、偏好极性相反、冲突摆证据由用户裁决、参照源只读”等设计思路，参考了：

- `1-dcjiang/n.e.k.o_plugin_temporal_memory`
  https://github.com/1-dcjiang/n.e.k.o_plugin_temporal_memory
  MIT License, Copyright (c) 1-dcjiang

本仓库是**独立实现**的通用 Skill，不包含该插件的运行时代码，不依赖 N.E.K.O SDK，也不是 N.E.K.O 插件。`temporal` 适配器只读取其 `export` JSON 的同形结构。

原插件中与本次抽象相关的设计位置：

- `engine.py`：`_add_or_confirm_semantic`、`resolve_conflict`、复认与冲突建组；
- `memory_store.py`：`conflict_group`、`materialize_conflict`、`resolve_conflict`；
- `scoring.py`：相似度、偏好极性、冲突判定；
- `README.md` / `docs/design.md`：矛盾先待确认、用户选一条、原话是证据。

本仓库没有复制其 sqlite schema、面板 UI、插件生命周期或宿主入口。
