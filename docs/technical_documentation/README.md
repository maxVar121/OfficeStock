# Комплект технической документации OfficeStock

| Документ | Word | PDF | Исходник |
|---|---|---|---|
| Общее описание программы | [DOCX](01_program_description.docx) | [PDF](01_program_description.pdf) | [Markdown](sources/01_program_description.md) |
| Описание архитектуры | [DOCX](02_architecture_description.docx) | [PDF](02_architecture_description.pdf) | [Markdown](sources/02_architecture_description.md) |
| Системные требования | [DOCX](03_system_requirements.docx) | [PDF](03_system_requirements.pdf) | [Markdown](sources/03_system_requirements.md) |
| Инструкция по сборке и установке | [DOCX](04_installation_manual.docx) | [PDF](04_installation_manual.pdf) | [Markdown](sources/04_installation_manual.md) |
| Методика проверки | [DOCX](05_test_methodology.docx) | [PDF](05_test_methodology.pdf) | [Markdown](sources/05_test_methodology.md) |
| Руководство пользователя | [DOCX](06_user_manual.docx) | [PDF](06_user_manual.pdf) | [Markdown](sources/06_user_manual.md) |

В описании архитектуры приведены шесть схем. Они показывают общую архитектуру, связи таблиц PostgreSQL, обработку запроса, проведение поступления, резервирование и жизненный цикл заказа. Исходники Graphviz и изображения находятся в [diagrams](diagrams/). Двенадцать снимков интерфейса получены на тестовых данных и находятся в [screenshots](screenshots/).

В методике 16 групп испытаний с ожидаемыми результатами и отдельная таблица фактических результатов девятого этапа. Сведения о проверках и известных границах испытаний приведены в [итоговом аудите](../final_audit.md). Шаблон оформления и применимость стандартов описаны в [нормативных ориентирах](sources/standards.md).
