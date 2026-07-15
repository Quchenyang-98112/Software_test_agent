"""
在线书店库存管理系统 (Online Bookstore Inventory Management System)
============================================================

一个功能丰富的书店管理后端 API，包含以下模块：
  - 图书管理（增删改查、库存控制）
  - 用户管理（注册、认证、权限）
  - 订单管理（创建、状态流转、库存扣减）
  - 搜索与推荐（模糊搜索、简单推荐算法）
  - 数据持久化（JSON 文件存储）

技术栈：纯 Python 标准库（http.server + json + threading）
运行方式：python bookstore_api.py
默认端口：8888
"""

import json
import hashlib
import threading
import re
import time
import os
import sys
import traceback
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from typing import Optional, Union, Callable
from enum import Enum
from functools import wraps
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta


# ===========================
# 数据模型 (Data Models)
# ===========================

class OrderStatus(Enum):
    """订单状态枚举"""
    PENDING = "pending"         # 待支付
    PAID = "paid"               # 已支付
    SHIPPING = "shipping"       # 配送中
    DELIVERED = "delivered"     # 已签收
    CANCELLED = "cancelled"     # 已取消
    REFUNDED = "refunded"       # 已退款


class UserRole(Enum):
    """用户角色枚举"""
    CUSTOMER = "customer"
    ADMIN = "admin"
    SELLER = "seller"


@dataclass
class Book:
    """图书数据模型"""
    book_id: str
    title: str
    author: str
    isbn: str
    price: float
    stock: int = 0
    category: str = "未分类"
    description: str = ""
    rating: float = 0.0
    rating_count: int = 0
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self):
        now = datetime.now().isoformat()
        if not self.created_at:
            self.created_at = now
        if not self.updated_at:
            self.updated_at = now

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict):
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def is_in_stock(self, quantity: int = 1) -> bool:
        """检查库存是否充足"""
        return self.stock >= quantity

    def reduce_stock(self, quantity: int) -> bool:
        """扣减库存，返回是否成功"""
        if self.stock < quantity:
            return False
        self.stock -= quantity
        self.updated_at = datetime.now().isoformat()
        return True

    def add_stock(self, quantity: int):
        """增加库存"""
        if quantity <= 0:
            raise ValueError(f"库存增加数量必须大于0，当前值: {quantity}")
        self.stock += quantity
        self.updated_at = datetime.now().isoformat()

    def update_rating(self, new_rating: float) -> float:
        """更新评分，返回新的平均评分"""
        if not (0 <= new_rating <= 5):
            raise ValueError(f"评分必须在0-5之间，当前值: {new_rating}")
        total = self.rating * self.rating_count + new_rating
        self.rating_count += 1
        self.rating = round(total / self.rating_count, 2)
        return self.rating


@dataclass
class User:
    """用户数据模型"""
    user_id: str
    username: str
    password_hash: str
    email: str = ""
    role: str = UserRole.CUSTOMER.value
    phone: str = ""
    address: str = ""
    balance: float = 0.0
    created_at: str = ""
    is_active: bool = True

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return asdict(self)

    def to_safe_dict(self) -> dict:
        """返回不含密码的安全用户信息"""
        d = self.to_dict()
        d.pop("password_hash", None)
        return d


@dataclass
class OrderItem:
    """订单项模型"""
    book_id: str
    title: str
    price: float
    quantity: int

    @property
    def subtotal(self) -> float:
        return self.price * self.quantity


@dataclass
class Order:
    """订单数据模型"""
    order_id: str
    user_id: str
    items: list  # list of OrderItem dicts
    total_amount: float
    status: str = OrderStatus.PENDING.value
    shipping_address: str = ""
    note: str = ""
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self):
        now = datetime.now().isoformat()
        if not self.created_at:
            self.created_at = now
        if not self.updated_at:
            self.updated_at = now

    def to_dict(self) -> dict:
        return asdict(self)

    def can_transition_to(self, target_status: OrderStatus) -> bool:
        """检查订单状态是否可以流转到目标状态"""
        valid_transitions = {
            OrderStatus.PENDING: [OrderStatus.PAID, OrderStatus.CANCELLED],
            OrderStatus.PAID: [OrderStatus.SHIPPING, OrderStatus.REFUNDED],
            OrderStatus.SHIPPING: [OrderStatus.DELIVERED, OrderStatus.REFUNDED],
            OrderStatus.DELIVERED: [OrderStatus.REFUNDED],
            OrderStatus.CANCELLED: [],
            OrderStatus.REFUNDED: [],
        }
        current = OrderStatus(self.status)
        return target_status in valid_transitions.get(current, [])


# ===========================
# 数据存储层 (Data Store)
# ===========================

class JSONDataStore:
    """基于 JSON 文件的简单数据持久化"""

    def __init__(self, filepath: str = "bookstore_data.json"):
        self.filepath = filepath
        self.lock = threading.RLock()
        self._data = {"books": {}, "users": {}, "orders": {}}
        self._load()

    def _load(self):
        """从文件加载数据"""
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                print(f"[WARN] 数据文件加载失败: {e}，使用空数据集")
                self._data = {"books": {}, "users": {}, "orders": {}}

    def save(self):
        """持久化数据到文件"""
        with self.lock:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)

    # ---- 图书操作 ----
    def add_book(self, book: Book):
        with self.lock:
            self._data["books"][book.book_id] = book.to_dict()
        self.save()

    def get_book(self, book_id: str) -> Optional[Book]:
        with self.lock:
            data = self._data["books"].get(book_id)
        return Book.from_dict(data) if data else None

    def get_all_books(self) -> list:
        with self.lock:
            return [Book.from_dict(v) for v in self._data["books"].values()]

    def update_book(self, book_id: str, updates: dict) -> Optional[Book]:
        with self.lock:
            if book_id not in self._data["books"]:
                return None
            self._data["books"][book_id].update(updates)
            self._data["books"][book_id]["updated_at"] = datetime.now().isoformat()
            book = Book.from_dict(self._data["books"][book_id])
        self.save()
        return book

    def delete_book(self, book_id: str) -> bool:
        with self.lock:
            if book_id not in self._data["books"]:
                return False
            del self._data["books"][book_id]
        self.save()
        return True

    # ---- 用户操作 ----
    def add_user(self, user: User):
        with self.lock:
            self._data["users"][user.user_id] = user.to_dict()
        self.save()

    def get_user(self, user_id: str) -> Optional[User]:
        with self.lock:
            data = self._data["users"].get(user_id)
        return User(**{k: v for k, v in data.items() if k in User.__dataclass_fields__}) if data else None

    def get_user_by_username(self, username: str) -> Optional[User]:
        with self.lock:
            for u_data in self._data["users"].values():
                if u_data.get("username") == username:
                    return User(**{k: v for k, v in u_data.items() if k in User.__dataclass_fields__})
        return None

    # ---- 订单操作 ----
    def add_order(self, order: Order):
        with self.lock:
            self._data["orders"][order.order_id] = order.to_dict()
        self.save()

    def get_order(self, order_id: str) -> Optional[Order]:
        with self.lock:
            data = self._data["orders"].get(order_id)
        if not data:
            return None
        items = [OrderItem(**item) if isinstance(item, dict) else item for item in data.get("items", [])]
        data["items"] = items
        return Order(**{k: v for k, v in data.items() if k in Order.__dataclass_fields__})

    def get_user_orders(self, user_id: str) -> list:
        with self.lock:
            return [
                Order(**{k: v for k, v in o_data.items() if k in Order.__dataclass_fields__})
                for o_data in self._data["orders"].values()
                if o_data.get("user_id") == user_id
            ]

    def update_order_status(self, order_id: str, new_status: OrderStatus) -> Optional[Order]:
        with self.lock:
            if order_id not in self._data["orders"]:
                return None
            order_data = self._data["orders"][order_id]
            order = Order(
                order_id=order_data["order_id"],
                user_id=order_data["user_id"],
                items=[OrderItem(**i) if isinstance(i, dict) else i for i in order_data.get("items", [])],
                total_amount=order_data["total_amount"],
                status=order_data["status"],
                shipping_address=order_data.get("shipping_address", ""),
                note=order_data.get("note", ""),
                created_at=order_data.get("created_at", ""),
                updated_at=order_data.get("updated_at", ""),
            )
            if not order.can_transition_to(new_status):
                return None
            order_data["status"] = new_status.value
            order_data["updated_at"] = datetime.now().isoformat()
        self.save()
        return Order(**{k: v for k, v in order_data.items() if k in Order.__dataclass_fields__})


# ===========================
# 业务逻辑层 (Business Logic)
# ===========================

class BookstoreService:
    """书店核心业务逻辑"""

    def __init__(self, store: JSONDataStore):
        self.store = store
        self._id_counter = int(time.time() * 1000)

    def _gen_id(self, prefix: str) -> str:
        """生成唯一 ID"""
        self._id_counter += 1
        return f"{prefix}_{self._id_counter}"

    # ---- 图书管理 ----
    def create_book(self, title: str, author: str, isbn: str,
                    price: float, stock: int = 0, category: str = "未分类",
                    description: str = "") -> Book:
        """创建新图书"""
        if not title or not title.strip():
            raise ValueError("书名不能为空")
        if not author or not author.strip():
            raise ValueError("作者不能为空")
        if price < 0:
            raise ValueError(f"价格不能为负数: {price}")
        if stock < 0:
            raise ValueError(f"库存不能为负数: {stock}")

        book = Book(
            book_id=self._gen_id("BOOK"),
            title=title.strip(),
            author=author.strip(),
            isbn=isbn.strip(),
            price=round(price, 2),
            stock=stock,
            category=category,
            description=description,
        )
        self.store.add_book(book)
        return book

    def get_book(self, book_id: str) -> Optional[Book]:
        return self.store.get_book(book_id)

    def list_books(self, category: str = "", keyword: str = "",
                   page: int = 1, page_size: int = 20) -> dict:
        """分页查询图书列表，支持分类和关键词过滤"""
        all_books = self.store.get_all_books()

        if category:
            all_books = [b for b in all_books if b.category == category]
        if keyword:
            kw = keyword.lower()
            all_books = [
                b for b in all_books
                if kw in b.title.lower() or kw in b.author.lower() or kw in b.description.lower()
            ]

        # 按评分降序排序
        all_books.sort(key=lambda b: b.rating, reverse=True)

        total = len(all_books)
        start = (page - 1) * page_size
        end = start + page_size
        page_books = all_books[start:end]

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, (total + page_size - 1) // page_size),
            "books": [b.to_dict() for b in page_books],
        }

    def update_book(self, book_id: str, title: str = "", author: str = "",
                    price: Optional[float] = None, stock: Optional[int] = None,
                    category: str = "", description: str = "") -> Optional[Book]:
        """更新图书信息"""
        updates = {}
        if title:
            updates["title"] = title.strip()
        if author:
            updates["author"] = author.strip()
        if price is not None:
            if price < 0:
                raise ValueError(f"价格不能为负数: {price}")
            updates["price"] = round(price, 2)
        if stock is not None:
            if stock < 0:
                raise ValueError(f"库存不能为负数: {stock}")
            updates["stock"] = stock
        if category:
            updates["category"] = category
        if description:
            updates["description"] = description

        if not updates:
            return self.store.get_book(book_id)
        return self.store.update_book(book_id, updates)

    def delete_book(self, book_id: str) -> bool:
        return self.store.delete_book(book_id)

    def rate_book(self, book_id: str, rating: float) -> Optional[Book]:
        """给图书评分"""
        book = self.store.get_book(book_id)
        if not book:
            return None
        try:
            new_rating = book.update_rating(rating)
        except ValueError:
            raise
        return self.store.update_book(book_id, {
            "rating": new_rating,
            "rating_count": book.rating_count,
        })

    # ---- 搜索与推荐 ----
    def search_books(self, query: str, limit: int = 10) -> list:
        """全文模糊搜索"""
        if not query or not query.strip():
            return []
        results = []
        q = query.lower().strip()
        for book in self.store.get_all_books():
            score = 0
            if q == book.title.lower():
                score += 100
            elif q in book.title.lower():
                score += 50
            elif any(word in book.title.lower() for word in q.split()):
                score += 30
            if q in book.author.lower():
                score += 40
            if q in book.category.lower():
                score += 20
            if q in book.description.lower():
                score += 10
            if score > 0:
                results.append((score, book))
        results.sort(key=lambda x: x[0], reverse=True)
        return [b.to_dict() for _, b in results[:limit]]

    def recommend_books(self, user_id: str, limit: int = 5) -> list:
        """基于用户历史订单的简单推荐算法"""
        orders = self.store.get_user_orders(user_id)
        if not orders:
            # 新用户：返回评分最高的图书
            all_books = self.store.get_all_books()
            all_books.sort(key=lambda b: b.rating, reverse=True)
            return [b.to_dict() for b in all_books[:limit]]

        # 统计用户购买过的分类偏好
        category_scores = {}
        author_scores = {}
        for order in orders:
            for item in order.items:
                book = self.store.get_book(item.book_id)
                if book:
                    w = item.quantity
                    category_scores[book.category] = category_scores.get(book.category, 0) + w
                    author_scores[book.author] = author_scores.get(book.author, 0) + w

        # 推荐同分类/同作者的高评分图书
        candidates = []
        purchased_ids = set()
        for order in orders:
            for item in order.items:
                purchased_ids.add(item.book_id)

        for book in self.store.get_all_books():
            if book.book_id in purchased_ids:
                continue
            score = book.rating * 10
            score += category_scores.get(book.category, 0) * 3
            score += author_scores.get(book.author, 0) * 5
            if score > 0:
                candidates.append((score, book))

        candidates.sort(key=lambda x: x[0], reverse=True)
        return [b.to_dict() for _, b in candidates[:limit]]

    # ---- 用户管理 ----
    def register_user(self, username: str, password: str,
                      email: str = "", phone: str = "", address: str = "") -> User:
        """用户注册"""
        if not username or not username.strip():
            raise ValueError("用户名不能为空")
        if not password or len(password) < 6:
            raise ValueError("密码长度至少6位")
        if self.store.get_user_by_username(username):
            raise ValueError(f"用户名已存在: {username}")

        user = User(
            user_id=self._gen_id("USR"),
            username=username.strip(),
            password_hash=self._hash_password(password),
            email=email.strip(),
            phone=phone.strip(),
            address=address.strip(),
            balance=0.0,
        )
        self.store.add_user(user)
        return user

    def authenticate_user(self, username: str, password: str) -> Optional[User]:
        """用户认证，成功返回 User，失败返回 None"""
        user = self.store.get_user_by_username(username)
        if not user:
            return None
        if not user.is_active:
            return None
        if user.password_hash != self._hash_password(password):
            return None
        return user

    def topup_balance(self, user_id: str, amount: float) -> Optional[float]:
        """用户充值"""
        if amount <= 0:
            raise ValueError(f"充值金额必须大于0: {amount}")
        user = self.store.get_user(user_id)
        if not user:
            return None
        user.balance += amount
        self.store.add_user(user)
        return user.balance

    # ---- 订单管理 ----
    def create_order(self, user_id: str, items: list[dict],
                     shipping_address: str = "", note: str = "") -> Order:
        """创建订单并扣减库存"""
        user = self.store.get_user(user_id)
        if not user:
            raise ValueError(f"用户不存在: {user_id}")

        if not items:
            raise ValueError("订单不能为空")

        order_items = []
        total = 0.0

        for item in items:
            book_id = item.get("book_id", "")
            quantity = item.get("quantity", 1)
            if quantity <= 0:
                raise ValueError(f"商品数量必须大于0: {book_id}")

            book = self.store.get_book(book_id)
            if not book:
                raise ValueError(f"图书不存在: {book_id}")
            if not book.is_in_stock(quantity):
                raise ValueError(f"库存不足: {book.title}, 需要{quantity}, 剩余{book.stock}")

            order_items.append(OrderItem(
                book_id=book_id,
                title=book.title,
                price=book.price,
                quantity=quantity,
            ))
            total += book.price * quantity

        # 检查余额
        if user.balance < total:
            raise ValueError(f"余额不足，需要 ¥{total:.2f}，当前余额 ¥{user.balance:.2f}")

        # 扣减库存和余额
        for oi in order_items:
            self.store.update_book(oi.book_id, {"stock": self.store.get_book(oi.book_id).stock - oi.quantity})
        user.balance -= total
        self.store.add_user(user)

        order = Order(
            order_id=self._gen_id("ORD"),
            user_id=user_id,
            items=[asdict(oi) for oi in order_items],
            total_amount=round(total, 2),
            shipping_address=shipping_address or user.address,
            note=note,
        )
        self.store.add_order(order)
        return order

    def get_order(self, order_id: str) -> Optional[Order]:
        return self.store.get_order(order_id)

    def get_user_orders(self, user_id: str) -> list:
        return self.store.get_user_orders(user_id)

    def update_order_status(self, order_id: str, new_status: OrderStatus) -> Optional[Order]:
        """更新订单状态"""
        result = self.store.update_order_status(order_id, new_status)
        if result and new_status == OrderStatus.REFUNDED:
            # 退款时恢复库存
            order = self.store.get_order(order_id)
            if order:
                for item in order.items:
                    book = self.store.get_book(item.book_id)
                    if book:
                        book.add_stock(item.quantity)
                        self.store.update_book(item.book_id, {"stock": book.stock})
        return result

    @staticmethod
    def _hash_password(password: str) -> str:
        """密码哈希"""
        return hashlib.sha256(f"bookstore_salt_{password}".encode()).hexdigest()

    def _init_sample_data(self):
        """初始化示例数据"""
        sample_books = [
            ("Python编程：从入门到实践", "Eric Matthes", "978-7-115-54608-1", 89.00, 50, "编程"),
            ("算法导论", "Thomas H. Cormen", "978-7-111-40701-0", 128.00, 20, "计算机科学"),
            ("深入理解计算机系统", "Randal E. Bryant", "978-7-111-54493-7", 139.00, 15, "计算机科学"),
            ("设计模式：可复用面向对象软件的基础", "GoF", "978-7-111-07575-2", 69.00, 30, "软件工程"),
            ("代码整洁之道", "Robert C. Martin", "978-7-115-21687-8", 59.00, 40, "软件工程"),
            ("重构：改善既有代码的设计", "Martin Fowler", "978-7-115-50831-2", 99.00, 25, "软件工程"),
            ("程序员修炼之道", "David Thomas", "978-7-121-38956-2", 89.00, 35, "编程"),
            ("领域驱动设计", "Eric Evans", "978-7-115-52579-8", 79.00, 18, "软件工程"),
        ]
        for title, author, isbn, price, stock, category in sample_books:
            self.create_book(title, author, isbn, price, stock, category)

        # 创建测试用户
        admin = self.register_user("admin", "admin123", email="admin@bookstore.com")
        admin.role = UserRole.ADMIN.value
        self.store.add_user(admin)

        customer = self.register_user("testuser", "test123", email="test@example.com", phone="13800138000", address="北京市朝阳区xxx路xxx号")
        self.topup_balance(customer.user_id, 1000.0)

        print(f"[INFO] 示例数据初始化完成: {len(sample_books)} 本书, 2 个用户")


# ===========================
# HTTP API 层 (HTTP Handler)
# ===========================

_service: Optional[BookstoreService] = None


def get_service() -> BookstoreService:
    global _service
    if _service is None:
        store = JSONDataStore("bookstore_data.json")
        _service = BookstoreService(store)
    return _service


class BookstoreHTTPHandler(BaseHTTPRequestHandler):
    """HTTP 请求处理器"""

    def log_message(self, format, *args):
        """自定义日志格式"""
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {args[0]}")

    # ---- 请求解析辅助方法 ----
    def _parse_path(self) -> tuple:
        """解析 URL 路径，返回 (路径段列表, 查询参数)"""
        parsed = urlparse(self.path)
        # 去除尾部斜杠后分割
        segments = [s for s in parsed.path.strip("/").split("/") if s]
        params = parse_qs(parsed.query)
        return segments, params

    def _read_body(self) -> dict:
        """读取并解析 JSON 请求体"""
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            return {}
        body = self.rfile.read(content_length).decode("utf-8")
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return {}

    def _send_json(self, data, status: int = 200):
        """发送 JSON 响应"""
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, PATCH, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"))

    def _send_error(self, message: str, status: int = 400):
        """发送错误响应"""
        self._send_json({"success": False, "error": message, "code": status}, status)

    def _send_success(self, data=None, message: str = "ok"):
        """发送成功响应"""
        self._send_json({"success": True, "message": message, "data": data})

    # ---- 请求身份验证 (简化版) ----
    def _get_current_user(self) -> Optional[User]:
        """从请求头获取当前用户（简化 Token 验证）"""
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            # 实际项目中应解析 JWT Token
            user_id = auth[7:]
            return get_service().store.get_user(user_id)
        return None

    # ---- 路由分发 ----
    def do_OPTIONS(self):
        """处理 CORS 预检请求"""
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, PATCH, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self):
        segments, params = self._parse_path()
        try:
            if segments == ["api", "health"]:
                self._handle_health()
            elif segments == ["api", "books"] and len(segments) == 2:
                self._handle_list_books(params)
            elif segments[:2] == ["api", "books"] and len(segments) == 3:
                self._handle_get_book(segments[2])
            elif segments == ["api", "books", "search"]:
                self._handle_search_books(params)
            elif segments[:2] == ["api", "users"] and len(segments) == 3:
                self._handle_get_user(segments[2])
            elif segments[:2] == ["api", "users"] and len(segments) == 4 and segments[3] == "orders":
                self._handle_get_user_orders(segments[2])
            elif segments[:2] == ["api", "orders"] and len(segments) == 3:
                self._handle_get_order(segments[2])
            elif segments == ["api", "recommendations"]:
                self._handle_recommendations(params)
            else:
                self._send_error("接口不存在", 404)
        except Exception as e:
            traceback.print_exc()
            self._send_error(str(e), 500)

    def do_POST(self):
        segments, params = self._parse_path()
        body = self._read_body()
        try:
            if segments == ["api", "books"]:
                self._handle_create_book(body)
            elif segments == ["api", "books", "rate"]:
                self._handle_rate_book(body)
            elif segments == ["api", "users", "register"]:
                self._handle_register_user(body)
            elif segments == ["api", "users", "login"]:
                self._handle_login_user(body)
            elif segments == ["api", "orders"]:
                self._handle_create_order(body)
            elif segments == ["api", "admin", "init"]:
                self._handle_init_data()
            else:
                self._send_error("接口不存在", 404)
        except Exception as e:
            traceback.print_exc()
            self._send_error(str(e), 500)

    def do_PUT(self):
        segments, _ = self._parse_path()
        body = self._read_body()
        try:
            if segments[:2] == ["api", "books"] and len(segments) == 3:
                self._handle_update_book(segments[2], body)
            elif segments[:2] == ["api", "orders"] and len(segments) == 4 and segments[3] == "status":
                self._handle_update_order_status(segments[2], body)
            else:
                self._send_error("接口不存在", 404)
        except Exception as e:
            traceback.print_exc()
            self._send_error(str(e), 500)

    def do_DELETE(self):
        segments, _ = self._parse_path()
        try:
            if segments[:2] == ["api", "books"] and len(segments) == 3:
                self._handle_delete_book(segments[2])
            else:
                self._send_error("接口不存在", 404)
        except Exception as e:
            traceback.print_exc()
            self._send_error(str(e), 500)

    # ---- API 处理器 ----
    def _handle_health(self):
        self._send_success({
            "status": "running",
            "version": "1.0.0",
            "timestamp": datetime.now().isoformat(),
            "service": "Bookstore Inventory Management System",
        })

    def _handle_create_book(self, body: dict):
        book = get_service().create_book(
            title=body.get("title", ""),
            author=body.get("author", ""),
            isbn=body.get("isbn", ""),
            price=float(body.get("price", 0)),
            stock=int(body.get("stock", 0)),
            category=body.get("category", "未分类"),
            description=body.get("description", ""),
        )
        self._send_success(book.to_dict(), "图书创建成功")

    def _handle_list_books(self, params: dict):
        category = params.get("category", [""])[0]
        keyword = params.get("keyword", [""])[0]
        page = int(params.get("page", ["1"])[0])
        page_size = int(params.get("page_size", ["20"])[0])
        result = get_service().list_books(category, keyword, page, page_size)
        self._send_success(result)

    def _handle_get_book(self, book_id: str):
        book = get_service().get_book(book_id)
        if not book:
            self._send_error(f"图书不存在: {book_id}", 404)
            return
        self._send_success(book.to_dict())

    def _handle_update_book(self, book_id: str, body: dict):
        book = get_service().update_book(
            book_id=book_id,
            title=body.get("title", ""),
            author=body.get("author", ""),
            price=body.get("price"),
            stock=body.get("stock"),
            category=body.get("category", ""),
            description=body.get("description", ""),
        )
        if not book:
            self._send_error(f"图书不存在: {book_id}", 404)
            return
        self._send_success(book.to_dict(), "图书更新成功")

    def _handle_delete_book(self, book_id: str):
        if get_service().delete_book(book_id):
            self._send_success(None, "图书删除成功")
        else:
            self._send_error(f"图书不存在: {book_id}", 404)

    def _handle_search_books(self, params: dict):
        query = params.get("q", [""])[0]
        limit = int(params.get("limit", ["10"])[0])
        results = get_service().search_books(query=query, limit=limit)
        self._send_success({"results": results, "query": query, "count": len(results)})

    def _handle_rate_book(self, body: dict):
        book_id = body.get("book_id", "")
        rating = float(body.get("rating", 0))
        book = get_service().rate_book(book_id, rating)
        if not book:
            self._send_error(f"图书不存在: {book_id}", 404)
            return
        self._send_success(book.to_dict(), "评分成功")

    def _handle_register_user(self, body: dict):
        user = get_service().register_user(
            username=body.get("username", ""),
            password=body.get("password", ""),
            email=body.get("email", ""),
            phone=body.get("phone", ""),
            address=body.get("address", ""),
        )
        self._send_success(user.to_safe_dict(), "注册成功")

    def _handle_login_user(self, body: dict):
        username = body.get("username", "")
        password = body.get("password", "")
        user = get_service().authenticate_user(username, password)
        if not user:
            self._send_error("用户名或密码错误", 401)
            return
        self._send_success({
            "user": user.to_safe_dict(),
            "token": user.user_id,  # 简化：直接用 user_id 作为 token
        }, "登录成功")

    def _handle_get_user(self, user_id: str):
        user = get_service().store.get_user(user_id)
        if not user:
            self._send_error(f"用户不存在: {user_id}", 404)
            return
        self._send_success(user.to_safe_dict())

    def _handle_create_order(self, body: dict):
        user_id = body.get("user_id", "")
        items = body.get("items", [])
        shipping_address = body.get("shipping_address", "")
        note = body.get("note", "")
        order = get_service().create_order(user_id, items, shipping_address, note)
        self._send_success(order.to_dict(), "订单创建成功")

    def _handle_get_order(self, order_id: str):
        order = get_service().get_order(order_id)
        if not order:
            self._send_error(f"订单不存在: {order_id}", 404)
            return
        self._send_success(order.to_dict())

    def _handle_get_user_orders(self, user_id: str):
        orders = get_service().get_user_orders(user_id)
        self._send_success([o.to_dict() for o in orders])

    def _handle_update_order_status(self, order_id: str, body: dict):
        new_status_str = body.get("status", "")
        try:
            new_status = OrderStatus(new_status_str)
        except ValueError:
            self._send_error(f"无效的订单状态: {new_status_str}", 400)
            return
        order = get_service().update_order_status(order_id, new_status)
        if not order:
            self._send_error(f"订单状态流转失败: {order_id}", 400)
            return
        self._send_success(order.to_dict(), "订单状态更新成功")

    def _handle_recommendations(self, params: dict):
        user_id = params.get("user_id", [""])[0]
        limit = int(params.get("limit", ["5"])[0])
        results = get_service().recommend_books(user_id, limit)
        self._send_success({"recommendations": results, "user_id": user_id})

    def _handle_init_data(self):
        get_service()._init_sample_data()
        self._send_success(None, "示例数据初始化完成")


# ===========================
# 应用入口 (Application Entry)
# ===========================

def create_app(host: str = "0.0.0.0", port: int = 8888) -> HTTPServer:
    """创建并配置 HTTP 服务器"""
    server = HTTPServer((host, port), BookstoreHTTPHandler)
    print(f"""
╔══════════════════════════════════════════════╗
║    📚 在线书店库存管理系统 v1.0.0            ║
║    Online Bookstore Inventory Management     ║
╠══════════════════════════════════════════════╣
║  服务地址: http://{host}:{port}                  ║
║  健康检查: http://{host}:{port}/api/health       ║
╚══════════════════════════════════════════════╝
""")
    return server


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8888

    # 初始化服务并加载示例数据
    svc = get_service()
    if not svc.store.get_all_books():
        svc._init_sample_data()

    # 启动服务器
    server = create_app(port=port)
    try:
        print("[INFO] 服务已启动，按 Ctrl+C 停止...")
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] 正在关闭服务...")
        server.shutdown()
        print("[INFO] 服务已停止")
