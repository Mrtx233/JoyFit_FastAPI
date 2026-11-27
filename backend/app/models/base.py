"""统一模型元数据、精确数值与具有明确时区的持久层类型。"""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, MetaData, text
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

SHANGHAI = timezone(timedelta(hours=8), name="Asia/Shanghai")
UTC_SQL_DEFAULT = text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))")


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "ix": "ix_%(table_name)s_%(column_0_name)s",
        }
    )


def utc_now() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """只接受有时区时间；持久化为无偏移UTC，读回恢复UTC时区。"""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("审计及会话时间必须明确时区")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class ShanghaiDateTime(TypeDecorator[datetime]):
    """业务时间只接受+08:00；持久化上海当地无偏移时间，不推测旧值时区。"""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if not isinstance(value, datetime) or value.utcoffset() != timedelta(hours=8):
            raise ValueError("业务时间必须明确使用+08:00偏移")
        return value.astimezone(SHANGHAI).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=SHANGHAI)


class DateOnly(TypeDecorator[date]):
    impl = Date
    cache_ok = True

    def process_bind_param(self, value: date | None, dialect: Dialect) -> date | None:
        if value is not None and (not isinstance(value, date) or isinstance(value, datetime)):
            raise ValueError("日期字段只接受date，不接受datetime")
        return value


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, server_default=UTC_SQL_DEFAULT
    )


class TimestampMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=UTC_SQL_DEFAULT,
    )


def scaled_integer(value: Decimal | int | float | None, scale: int) -> int | None:
    """按十进制精确转换；不舍入，不让bool、非有限数或超精度值进入比例列。"""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, Decimal | int | float):
        raise ValueError("比例数值必须是有限数字")
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("比例数值必须是有限数字")
    places = len(str(scale)) - 1
    if scale != 10**places:
        raise ValueError("比例必须是10的非负整数次幂")
    sign, digits, exponent = number.as_tuple()
    if not isinstance(exponent, int):
        raise ValueError("比例数值必须是有限数字")
    if number.is_zero():
        return 0
    shifted = exponent + places
    if shifted < 0:
        fractional = -shifted
        if fractional >= len(digits) or any(digits[-fractional:]):
            raise ValueError("数值超出允许的小数精度")
        digits = digits[:-fractional]
        shifted = 0
    if len(digits) + shifted > 19:
        raise ValueError("比例整数超出SQLite整数范围")
    result = int("".join(str(digit) for digit in digits) + "0" * shifted)
    if result > 2**63 - 1 + sign:
        raise ValueError("比例整数超出SQLite整数范围")
    return -result if sign else result


def decimal_value(value: int | None, scale: int) -> Decimal | None:
    if value is None:
        return None
    return Decimal(
        (int(value < 0), tuple(int(digit) for digit in str(abs(value))), -(len(str(scale)) - 1))
    )


def integer_check(
    column: str,
    minimum: int | None = None,
    maximum: int | None = None,
    *,
    allowed: tuple[int, ...] | None = None,
    nullable: bool = False,
) -> CheckConstraint:
    terms = [f"typeof({column}) = 'integer'"]
    if minimum is not None:
        terms.append(f"{column} >= {minimum}")
    if maximum is not None:
        terms.append(f"{column} <= {maximum}")
    if allowed is not None:
        terms.append(f"{column} IN ({', '.join(str(value) for value in allowed)})")
    expression = " AND ".join(terms)
    if nullable:
        expression = f"{column} IS NULL OR ({expression})"
    return CheckConstraint(expression, name=f"{column}_value")


def text_check(
    column: str,
    maximum: int,
    *,
    nullable: bool = False,
    minimum: int = 1,
    byte_limit: int | None = None,
) -> CheckConstraint:
    terms = [
        f"typeof({column}) = 'text'",
        f"length({column}) BETWEEN {minimum} AND {maximum}",
        f"instr({column}, char(0)) = 0",
    ]
    if minimum:
        terms.append(f"length(trim({column})) >= {minimum}")
    if byte_limit is not None:
        terms.append(f"length(CAST({column} AS BLOB)) <= {byte_limit}")
    expression = " AND ".join(terms)
    if nullable:
        expression = f"{column} IS NULL OR ({expression})"
    return CheckConstraint(expression, name=f"{column}_length")


def date_check(column: str, *, nullable: bool = False) -> CheckConstraint:
    expression = (
        f"typeof({column}) = 'text' AND length({column}) = 10 "
        f"AND instr({column}, char(0)) = 0 AND substr({column}, 1, 4) BETWEEN '0001' AND '9999' "
        f"AND date({column}, '+0 days') IS NOT NULL AND date({column}, '+0 days') = {column}"
    )
    if nullable:
        expression = f"{column} IS NULL OR ({expression})"
    return CheckConstraint(expression, name=f"{column}_date")


def datetime_check(column: str, *, nullable: bool = False) -> CheckConstraint:
    expression = (
        f"typeof({column}) = 'text' AND length({column}) = 26 "
        f"AND instr({column}, char(0)) = 0 AND substr({column}, 1, 4) BETWEEN '0001' AND '9999' "
        f"AND substr({column}, 12, 2) BETWEEN '00' AND '23' "
        f"AND strftime('%Y-%m-%d %H:%M:%S', substr({column}, 1, 19)) IS NOT NULL "
        f"AND substr({column}, 1, 19) = strftime('%Y-%m-%d %H:%M:%S', substr({column}, 1, 19)) "
        f"AND date(substr({column}, 1, 10), '+0 days') = substr({column}, 1, 10) "
        f"AND substr({column}, 20, 1) = '.' "
        f"AND substr({column}, 21) NOT GLOB '*[^0-9]*'"
    )
    if nullable:
        expression = f"{column} IS NULL OR ({expression})"
    return CheckConstraint(expression, name=f"{column}_datetime")
