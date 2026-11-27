"""仅提取旧种子使用的字面量 INSERT；本模块不连接或执行数据库。"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

type LegacyValue = str | int | Decimal | None
type LegacyTables = dict[str, list[dict[str, LegacyValue]]]


class LegacySourceError(ValueError):
    """错误只含位置和固定错误码，绝不拼接 SQL、字段值或底层异常。"""

    def __init__(
        self,
        code: str,
        source_name: str,
        text: str = "",
        offset: int = 0,
        *,
        line_number: int | None = None,
    ) -> None:
        safe_name = source_name.replace("\\", "/")
        if (
            safe_name.startswith("/")
            or ".." in safe_name.split("/")
            or any(
                not (character.isascii() and (character.isalnum() or character in "_./-"))
                for character in safe_name
            )
        ):
            safe_name = "<input>"
        self.code = code
        self.source_name = safe_name
        self.line = line_number if line_number is not None else text.count("\n", 0, offset) + 1
        self.column = offset - text.rfind("\n", 0, offset)
        super().__init__(f"{safe_name}:{self.line}:{self.column} [{code}] 旧数据格式不受支持")


def _line_comment_at(text: str, position: int) -> bool:
    return text.startswith("--", position) and (
        position + 2 == len(text) or text[position + 2].isspace()
    )


def _statements(sql: str, source_name: str) -> Iterator[tuple[str, int, str]]:
    """按词法状态识别终止符；引号、注释和 DELIMITER 内的分号不切段。"""
    position, start = 0, 0
    delimiter = ";"
    state = "normal"
    state_start = 0
    has_code = False
    while position < len(sql):
        character = sql[position]
        if state == "line_comment":
            if character in "\r\n":
                state = "normal"
            position += 1
            continue
        if state == "block_comment":
            if sql.startswith("*/", position):
                state = "normal"
                position += 2
            else:
                position += 1
            continue
        if state in {"'", '"', "`"}:
            if character == "\\" and state != "`":
                position += 2
            elif character == state:
                if position + 1 < len(sql) and sql[position + 1] == state:
                    position += 2
                else:
                    state = "normal"
                    position += 1
            else:
                position += 1
            continue
        if not has_code and (position == 0 or sql[position - 1] in "\r\n"):
            end = sql.find("\n", position)
            end = len(sql) if end == -1 else end
            line = sql[position:end].strip()
            if line.upper().startswith("DELIMITER"):
                parts = line.split()
                if (
                    len(parts) != 2
                    or parts[0].upper() != "DELIMITER"
                    or parts[1] not in {";", "$$", "//"}
                ):
                    raise LegacySourceError("unsupported_delimiter", source_name, sql, position)
                delimiter = parts[1]
                position = end + (end < len(sql))
                start = position
                continue
        if _line_comment_at(sql, position) or character == "#":
            state = "line_comment"
            position += 2 if character == "-" else 1
            continue
        if sql.startswith("/*", position):
            state, state_start = "block_comment", position
            position += 2
            continue
        if character in {"'", '"', "`"}:
            state, state_start = character, position
            has_code = True
            position += 1
            continue
        if sql.startswith(delimiter, position):
            if has_code:
                yield sql[start:position], start, delimiter
            position += len(delimiter)
            start, has_code = position, False
            continue
        has_code = has_code or not character.isspace()
        position += 1
    if state not in {"normal", "line_comment"}:
        raise LegacySourceError("unterminated_quote_or_comment", source_name, sql, state_start)
    if has_code:
        if delimiter != ";":
            raise LegacySourceError("unterminated_delimited_statement", source_name, sql, start)
        yield sql[start:], start, delimiter


@dataclass(frozen=True, slots=True)
class _Token:
    kind: str
    value: LegacyValue
    offset: int


class _Lexer:
    def __init__(self, text: str, source_name: str, original: str, start: int) -> None:
        self.text = text
        self.source_name = source_name
        self.original = original
        self.start = start
        self.position = 0

    def error(self, code: str, offset: int | None = None) -> LegacySourceError:
        return LegacySourceError(
            code,
            self.source_name,
            self.original,
            self.start + (self.position if offset is None else offset),
        )

    def next(self) -> _Token:
        text = self.text
        while self.position < len(text):
            if text[self.position].isspace():
                self.position += 1
            elif _line_comment_at(text, self.position) or text[self.position] == "#":
                end = text.find("\n", self.position)
                self.position = len(text) if end == -1 else end + 1
            elif text.startswith("/*", self.position):
                end = text.find("*/", self.position + 2)
                if end == -1:
                    raise self.error("unterminated_quote_or_comment")
                self.position = end + 2
            else:
                break
        offset = self.position
        if offset == len(text):
            return _Token("eof", None, offset)
        character = text[offset]
        if character in {"'", '"', "`"}:
            return self._quoted(character, offset)
        if character.isascii() and (character.isalpha() or character == "_"):
            self.position += 1
            while (
                self.position < len(text)
                and text[self.position].isascii()
                and (text[self.position].isalnum() or text[self.position] in "_$")
            ):
                self.position += 1
            return _Token("word", text[offset : self.position], offset)
        if (
            character.isascii()
            and character.isdigit()
            or (
                character in "+-."
                and self.position + 1 < len(text)
                and (
                    text[self.position + 1].isdigit()
                    or (character in "+-" and text[self.position + 1] == ".")
                )
            )
        ):
            return self._number(offset)
        self.position += 1
        return _Token(character, character, offset)

    def _quoted(self, quote: str, offset: int) -> _Token:
        self.position += 1
        value: list[str] = []
        escapes = {
            "0": "\x00",
            "b": "\b",
            "n": "\n",
            "r": "\r",
            "t": "\t",
            "Z": "\x1a",
            "\\": "\\",
            "'": "'",
            '"': '"',
        }
        while self.position < len(self.text):
            character = self.text[self.position]
            self.position += 1
            if character == quote:
                if self.position < len(self.text) and self.text[self.position] == quote:
                    value.append(quote)
                    self.position += 1
                    continue
                return _Token("identifier" if quote == "`" else "string", "".join(value), offset)
            if character == "\\" and quote != "`":
                if self.position == len(self.text) or self.text[self.position] not in escapes:
                    raise self.error("unsupported_string_escape", offset)
                value.append(escapes[self.text[self.position]])
                self.position += 1
            else:
                value.append(character)
        raise self.error("unterminated_quote_or_comment", offset)

    def _number(self, offset: int) -> _Token:
        text = self.text
        if text[self.position] in "+-":
            self.position += 1
        digits = 0
        while (
            self.position < len(text)
            and text[self.position].isascii()
            and text[self.position].isdigit()
        ):
            self.position += 1
            digits += 1
        decimal = self.position < len(text) and text[self.position] == "."
        if decimal:
            self.position += 1
            while (
                self.position < len(text)
                and text[self.position].isascii()
                and text[self.position].isdigit()
            ):
                self.position += 1
                digits += 1
        if not digits:
            raise self.error("unsupported_value", offset)
        exponent = self.position < len(text) and text[self.position] in "eE"
        if exponent:
            self.position += 1
            if self.position < len(text) and text[self.position] in "+-":
                self.position += 1
            exponent_start = self.position
            while (
                self.position < len(text)
                and text[self.position].isascii()
                and text[self.position].isdigit()
            ):
                self.position += 1
            if exponent_start == self.position:
                raise self.error("unsupported_value", offset)
        try:
            literal = text[offset : self.position]
            value = Decimal(literal) if decimal or exponent else int(literal)
        except (ValueError, InvalidOperation):
            raise self.error("unsupported_value", offset) from None
        return _Token("number", value, offset)


class _InsertParser:
    def __init__(self, lexer: _Lexer, table_columns: Mapping[str, tuple[str, ...]]) -> None:
        self.lexer = lexer
        self.table_columns = table_columns
        self.token = lexer.next()

    def advance(self) -> _Token:
        token = self.token
        self.token = self.lexer.next()
        return token

    def require(self, kind: str, value: str | None = None) -> _Token:
        if self.token.kind != kind or (
            value is not None and str(self.token.value).upper() != value
        ):
            raise self.lexer.error("unsupported_insert_syntax", self.token.offset)
        return self.advance()

    def identifier(self) -> str:
        if self.token.kind not in {"word", "identifier"} or not isinstance(self.token.value, str):
            raise self.lexer.error("unsupported_insert_syntax", self.token.offset)
        return str(self.advance().value)

    def parse(self) -> tuple[str, list[dict[str, LegacyValue]]]:
        self.require("word", "INTO")
        table = self.identifier()
        if table not in self.table_columns:
            raise self.lexer.error("unknown_table", self.token.offset)
        columns = self.table_columns[table]
        if self.token.kind == "(":
            self.advance()
            selected = [self.identifier()]
            while self.token.kind == ",":
                self.advance()
                selected.append(self.identifier())
            self.require(")")
            if len(set(selected)) != len(selected) or any(
                column not in columns for column in selected
            ):
                raise self.lexer.error("unknown_or_duplicate_column", self.token.offset)
            columns = tuple(selected)
        self.require("word", "VALUES")
        rows: list[dict[str, LegacyValue]] = []
        while True:
            self.require("(")
            values: list[LegacyValue] = []
            while True:
                token = self.token
                if token.kind in {"number", "string"}:
                    values.append(token.value)
                    self.advance()
                elif token.kind == "word" and str(token.value).upper() == "NULL":
                    values.append(None)
                    self.advance()
                else:
                    raise self.lexer.error("unsupported_value", token.offset)
                if self.token.kind != ",":
                    break
                self.advance()
            self.require(")")
            if len(values) != len(columns):
                raise self.lexer.error("column_count_mismatch", self.token.offset)
            rows.append(dict(zip(columns, values, strict=True)))
            if self.token.kind != ",":
                break
            self.advance()
        self.require("eof")
        return table, rows


def _ignore_control_statement(
    command: str, lexer: _Lexer, delimiter: str, command_offset: int
) -> None:
    """只接受明确的非数据语句；不执行，也不猜测未知命令的效果。"""

    def require_word(*allowed: str) -> str:
        token = lexer.next()
        word = str(token.value).upper()
        if token.kind != "word" or allowed and word not in allowed:
            raise lexer.error("unsupported_statement", token.offset)
        return word

    def require_end() -> None:
        token = lexer.next()
        if token.kind != "eof":
            raise lexer.error("unsupported_statement", token.offset)

    if command == "USE":
        token = lexer.next()
        if token.kind not in {"word", "identifier"}:
            raise lexer.error("unsupported_statement", token.offset)
        require_end()
        return
    if command == "SET":
        token = lexer.next()
        word = str(token.value).upper()
        if token.kind == "word" and word == "NAMES":
            require_word("UTF8MB4", "UTF8", "UTF8MB3")
            require_end()
            return
        user_variable = token.kind == "@"
        if user_variable:
            require_word()
        else:
            if token.kind == "word" and word == "SESSION":
                word = require_word()
            if token.kind != "word" or word != "FOREIGN_KEY_CHECKS":
                raise lexer.error("unsupported_statement", token.offset)
        token = lexer.next()
        if token.kind != "=":
            raise lexer.error("unsupported_statement", token.offset)
        token = lexer.next()
        if token.kind == "@":
            token = lexer.next()
            if token.kind == "@" and user_variable:
                require_word("SESSION")
                token = lexer.next()
                if token.kind != ".":
                    raise lexer.error("unsupported_statement", token.offset)
                require_word("FOREIGN_KEY_CHECKS")
            elif token.kind != "word":
                raise lexer.error("unsupported_statement", token.offset)
        elif user_variable:
            if token.kind not in {"number", "string"} and not (
                token.kind == "word" and str(token.value).upper() == "NULL"
            ):
                raise lexer.error("unsupported_statement", token.offset)
        elif token.kind != "number" or token.value not in {0, 1}:
            raise lexer.error("unsupported_statement", token.offset)
        require_end()
        return
    if command == "START":
        require_word("TRANSACTION")
        require_end()
        return
    if command in {"BEGIN", "COMMIT", "ROLLBACK"}:
        token = lexer.next()
        if token.kind == "word" and str(token.value).upper() == "WORK":
            require_end()
        elif token.kind != "eof":
            raise lexer.error("unsupported_statement", token.offset)
        return
    ddl_kinds = {"TABLE", "VIEW", "DATABASE", "SCHEMA", "INDEX"}
    routine_kinds = {"PROCEDURE", "FUNCTION", "TRIGGER", "EVENT"}
    if command == "ALTER":
        require_word("TABLE")
        return
    if command in {"CREATE", "DROP"}:
        kind = require_word(*(ddl_kinds | routine_kinds))
        if command == "CREATE" and kind in routine_kinds and delimiter == ";":
            # 默认分号不能切开复合过程后再把内部 INSERT 当作顶层数据。
            while True:
                token = lexer.next()
                if token.kind == "eof":
                    break
                if token.kind == "word" and str(token.value).upper() == "BEGIN":
                    raise lexer.error("routine_requires_delimiter", token.offset)
        return
    raise lexer.error("unsupported_statement", command_offset)


def parse_sql_inserts(
    sql: str,
    *,
    table_columns: Mapping[str, tuple[str, ...]],
    source_name: str = "<input>",
) -> LegacyTables:
    """支持显式/省略列、多个字面量元组；其他写入语法明确拒绝。

    仅白名单内的 DDL/USE/SET/事务/过程定义不执行。SET 只允许 UTF-8 声明、
    外键检查开关和字面量用户变量；不能静默忽略会改变词法规则的 sql_mode。
    带 BEGIN 的过程必须以 DELIMITER $$ 或 // 成组界定。其他命令明确拒绝。
    """
    tables: LegacyTables = {}
    for statement, start, delimiter in _statements(sql, source_name):
        lexer = _Lexer(statement, source_name, sql, start)
        first = lexer.next()
        if first.kind != "word":
            raise lexer.error("unsupported_statement", first.offset)
        command = str(first.value).upper()
        if command != "INSERT":
            _ignore_control_statement(command, lexer, delimiter, first.offset)
            continue
        table, records = _InsertParser(lexer, table_columns).parse()
        tables.setdefault(table, []).extend(records)
    return tables
