"""Luật chơi cờ: quyết định một dãy quân liền nhau có thắng hay không.

`Board` giữ một đối tượng luật (composition) và hỏi luật đó mỗi khi có dãy quân
mới, nên thêm luật mới không phải sửa `Board`.

Hai luật trong game:

* **normal** - luật thông thường: 5 quân liền nhau (hoặc hơn) là thắng, không
  quan tâm hai đầu dãy có bị chặn hay không.
* **vietnam** - luật Việt Nam (chặn 2 đầu): dãy đúng 5 quân **chỉ không thắng khi cả
  hai đầu đều bị chặn** (ô ngay ngoài đầu dãy nằm trong bàn và còn trống thì đầu đó
  mở). Chặn một đầu vẫn thắng. Rìa bàn cũng tính là bị chặn. Dãy 6 quân trở lên
  luôn thắng.
"""


class WinRule:
    """Luật thắng thua. Lớp cơ sở: đủ số quân liền nhau là thắng."""

    key = ""
    label = ""
    description = ""
    board_label = ""
    list_label = ""

    def accepts(self, run_length, open_start, open_end, win_length):
        """Dãy quân có thắng theo luật này không?

        run_length - số quân liền nhau trong một hướng
        open_start - đầu trước của dãy còn mở (không bị quân địch chặn)
        open_end   - đầu sau của dãy còn mở
        win_length - số quân cần có để thắng
        """
        return run_length >= win_length

class NormalRule(WinRule):
    """Luật thông thường: 5 quân liền nhau là thắng."""

    key = "normal"
    label = "Normal"
    description = "Thông thường: 5 in a row (or more) wins. The two ends do not matter."
    board_label = "Rule: Normal (5+ wins)"
    list_label = "Normal (5+ wins)"

    def accepts(self, run_length, open_start, open_end, win_length):
        return run_length >= win_length


class VietnamRule(WinRule):
    """Luật Việt Nam: chặn 2 đầu."""

    key = "vietnam"
    label = "Vietnamese"
    description = "Chặn 2 đầu: 5 in a row wins unless both ends are blocked. 6+ wins."
    board_label = "Rule: Vietnamese (chặn 2 đầu)"
    list_label = "Vietnamese (chặn 2 đầu)"

    def accepts(self, run_length, open_start, open_end, win_length):
        if run_length > win_length:
            # Quá 5 quân thì không chặn được nữa.
            return True
        if run_length < win_length:
            return False
        # Đúng 5 quân: chỉ không thắng khi cả hai đầu đều bị chặn.
        return open_start or open_end


RULES = (NormalRule(), VietnamRule())
DEFAULT_RULE = RULES[0]


def rule_by_key(key):
    """Luật theo khóa lưu trong file; khóa lạ hoặc thiếu thì dùng luật mặc định."""
    for rule in RULES:
        if rule.key == key:
            return rule
    return DEFAULT_RULE
