from enum import StrEnum

from .models.enums import UserRole


class Permission(StrEnum):
    USERS_MANAGE = "users:manage"
    CATALOG_READ = "catalog:read"
    CATALOG_MANAGE = "catalog:manage"
    WAREHOUSE_MANAGE = "warehouses:manage"
    STOCK_READ = "stock:read"
    STOCK_OPERATE = "stock:operate"
    STOCK_HISTORY_READ = "stock_history:read"
    CUSTOMERS_MANAGE = "customers:manage"
    CUSTOMERS_DELETE = "customers:delete"
    SUPPLIERS_READ = "suppliers:read"
    SUPPLIERS_MANAGE = "suppliers:manage"
    ORDERS_READ = "orders:read"
    ORDERS_MANAGE = "orders:manage"
    ORDERS_FULFILL = "orders:fulfill"
    RECEIPTS_MANAGE = "receipts:manage"
    RECEIPTS_CANCEL = "receipts:cancel"
    SALES_REPORTS_READ = "sales_reports:read"
    STOCK_REPORTS_READ = "stock_reports:read"


ROLE_PERMISSIONS: dict[UserRole, frozenset[Permission]] = {
    UserRole.ADMIN: frozenset(Permission),
    UserRole.MANAGER: frozenset({
        Permission.CATALOG_READ, Permission.STOCK_READ, Permission.CUSTOMERS_MANAGE,
        Permission.ORDERS_READ, Permission.ORDERS_MANAGE, Permission.SALES_REPORTS_READ,
    }),
    UserRole.WAREHOUSE_KEEPER: frozenset({
        Permission.CATALOG_READ, Permission.STOCK_READ, Permission.RECEIPTS_MANAGE,
        Permission.STOCK_OPERATE, Permission.ORDERS_READ, Permission.ORDERS_FULFILL, Permission.STOCK_HISTORY_READ,
        Permission.SUPPLIERS_READ, Permission.STOCK_REPORTS_READ,
    }),
}
