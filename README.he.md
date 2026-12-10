<p align="left">
  <a href="README.md">English</a> | <strong>עברית</strong>
</p>

# Everything Linux

אפליקציית שולחן עבודה מהירה לחיפוש קבצים ותיקיות בכל הכוננים במערכת **Linux**, מבוססת על מנוע האינדוקס **`plocate`** (חיפוש במילי-שניות על פני מיליוני קבצים) ועל **Python + GTK3**.

<p align="center">
  <img src="screen-shots/HE/search-results.png" alt="Everything Linux — תוצאות חיפוש מיידיות בכל הכוננים" width="100%">
</p>

<table dir="rtl">
  <tr>
    <td width="50%"><img src="screen-shots/HE/home.png" alt="מסך הבית עם טיפים לחיפוש"></td>
    <td width="50%"><img src="screen-shots/HE/extension-filter.png" alt="סינון לפי סיומת מדויקת"></td>
  </tr>
  <tr>
    <td align="center"><sub>מסך הבית עם טיפים לחיפוש מהיר</sub></td>
    <td align="center"><sub>סינון לפי סיומת קובץ מדויקת</sub></td>
  </tr>
</table>

> **תאימות מערכת הפעלה:** האפליקציה מיועדת ל-**Linux בלבד** (מבוססת `plocate` ו-GTK3). למשתמשי Windows מומלץ להשתמש בגרסה המקורית של [voidtools Everything](https://www.voidtools.com/).

## התקנה מהירה בפקודה אחת (Linux)

הדבק את הפקודה הבאה בטרמינל — התוכנה תותקן אוטומטית, תיצור אייקון בשולחן העבודה ובתפריט האפליקציות, תוסיף את הפקודה `everything-linux`, ותבנה אינדקס ראשוני לכל הכוננים המחוברים:

```bash
curl -fsSL https://raw.githubusercontent.com/464david464/everything-linux/main/install.sh | bash
```

### התקנה מחבילת ‎.deb (Ubuntu / Linux Mint / Debian)

הורד את הקובץ `everything-linux_<version>_all.deb` מ[הגרסה האחרונה](https://github.com/464david464/everything-linux/releases/latest), ואז לחץ עליו פעמיים או הרץ:

```bash
sudo apt install ./everything-linux_*_all.deb
```

`apt` מתקין אוטומטית את כל התלויות. האפליקציה תופיע בתפריט האפליקציות וכפקודה `everything-linux`, והאינדקס נבנה בהפעלה הראשונה. להסרה: `sudo apt remove everything-linux`.

לבניית החבילה בעצמך: `packaging/build-deb.sh 1.0.0` (הקובץ נוצר בתיקייה `dist/`).

### התקנה ידנית דרך Git
```bash
git clone https://github.com/464david464/everything-linux.git
cd everything-linux
chmod +x install.sh
./install.sh
```

### דרישות מערכת
- Linux (תומך ב-Ubuntu / Linux Mint / Debian, **Arch Linux / Manjaro / EndeavourOS** ו-**Fedora**)
- `plocate`
- `python3`, PyGObject + GTK3 (`python3-gi` / `python-gobject`, `gtk3`), `librsvg`

סקריפט ההתקנה בודק ומתקין אוטומטית חבילות חסרות באמצעות `apt`, `pacman` או `dnf`.

## יכולות עיקריות

- **חיפוש מיידי בכל הכוננים:** תוצאות בזמן אמת תוך מילי-שניות על פני `/` כולל כוננים משניים וחיצוניים (`/media`, `/mnt`, `/run/media`).
- **סינון לפי סוג קובץ / תיקייה:**
  - קטגוריות מהירות: הכל, תיקיות בלבד, קבצים בלבד, מסמכים, תמונות, וידאו, אודיו, קוד, ארכיונים.
  - סינון לפי סיומת מדויקת (בחירה מתפריט או הזנת כל סיומת חופשית).
  - סינון לפי כונן או תיקיית מקור (כולל בחירת תיקייה מותאמת אישית).
  - מתג להסתרת קבצים ותיקיות מוסתרים.
- **אופרטורים בשורת החיפוש:**
  - `*.pdf` — חיפוש לפי תבנית סיומת
  - `ext:mp4` — סינון לפי סיומת
  - `folder:` / `file:` — הגבלה לתיקיות בלבד או קבצים בלבד
- **חיפושים אחרונים:** שמירה אוטומטית של היסטוריית חיפושים לגישה מהירה בלחיצה.
- **תפריט קליק ימני:**
  - פתיחת תיקיית המקור והדגשת הקובץ במנהל הקבצים
  - פתיחת הקובץ או התיקייה
  - פתיחת טרמינל בתיקיית המקור
  - סינון חיפוש בתוך התיקייה או לפי סיומת הקובץ
  - העתקת נתיב מלא או שם קובץ
- **מיון תוצאות:** מיון לפי שם, סוג, נתיב, גודל או תאריך שינוי.
- **תמיכה בשפות:** ברירת מחדל ב**אנגלית (LTR)** עם החלפה מיידית ל**עברית (RTL)** דרך תפריט הדגל בסרגל העליון (נשמר אוטומטית).

## קיצורי מקלדת

| קיצור | פעולה |
|---|---|
| `Ctrl+F` / `Ctrl+L` | מיקוד בשורת החיפוש |
| `↓` / `↑` | מעבר בין שורת החיפוש לטבלת התוצאות |
| `Enter` | פתיחת קובץ / תיקייה נבחרים |
| `Ctrl+Enter` | פתיחת תיקיית המקור והדגשת הקובץ |
| `Ctrl+C` | העתקת נתיב מלא של הפריט הנבחר |
| `Alt+1` עד `Alt+9` | החלפה מהירה בין קטגוריות הסינון |
| `Esc` | ניקוי שורת החיפוש / איפוס מסננים |

## הסרה

```bash
curl -fsSL https://raw.githubusercontent.com/464david464/everything-linux/main/uninstall.sh | bash
```
או מקומית:
```bash
~/.local/share/everything-linux/uninstall.sh
```

## רישיון

MIT License — ראה [LICENSE](LICENSE).

---

נבנה ופורסם באהבה ❤️ לקהילת הקוד הפתוח על ידי **Antigravity** (Google DeepMind) בשיתוף **464david464**.
