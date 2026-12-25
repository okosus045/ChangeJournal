"""Small native desktop frontend; only user-selected snapshot files are accessed."""
from __future__ import annotations
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import queue
from pathlib import Path
from .core import capture_windows, compare, load, render, save_new

BG, PANEL, TEXT, MUTED, ACCENT, BORDER = "#131820", "#1a222e", "#eef4fb", "#9aa9bc", "#327ee0", "#344255"

class Window:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("ChangeJournal")
        root.geometry("1000x690")
        root.minsize(720, 470)
        root.configure(background=BG)
        root.option_add("*Font", "{Segoe UI} 10")
        self.before = tk.StringVar()
        self.after = tk.StringVar()
        self.lang = tk.StringVar(value="en")
        self.status = tk.StringVar(value="Local only  •  Read-only inventory")
        self.summary = tk.StringVar(value="NO COMPARISON")
        self.report = None
        self.cancel_event: threading.Event | None = None
        self._theme()
        frame = ttk.Frame(root, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="CHANGE JOURNAL", style="Kicker.TLabel").pack(anchor="w")
        ttk.Label(frame, text="See what changed on your PC.", style="Title.TLabel").pack(anchor="w", pady=(2,3))
        ttk.Label(frame, text="Capture a known-good baseline and compare it with a later inventory.", style="Muted.TLabel").pack(anchor="w", pady=(0, 15))
        files = ttk.Frame(frame, style="Card.TFrame", padding=(14,12))
        files.pack(fill="x")
        for name, var in (("Baseline", self.before), ("Current", self.after)):
            line = ttk.Frame(files, style="Card.TFrame")
            line.pack(fill="x", pady=4)
            ttk.Label(line, text=name, width=9, style="Card.TLabel").pack(side="left")
            ttk.Entry(line, textvariable=var).pack(side="left", fill="x", expand=True, padx=6, ipady=4)
            ttk.Button(line, text="Browse…", command=lambda v=var: self.pick(v)).pack(side="left")
        toolbar = ttk.Frame(frame)
        toolbar.pack(fill="x", pady=(12,15))
        self.capture_button = ttk.Button(toolbar, text="Capture snapshot", command=self.capture)
        self.capture_button.pack(side="left", padx=(0, 6))
        self.cancel_button = ttk.Button(toolbar,text="Cancel", command=self.cancel_capture, state="disabled")
        self.cancel_button.pack(side="left", padx=(0,6))
        self.compare_button = ttk.Button(toolbar, text="Compare", style="Accent.TButton", command=self.do_compare)
        self.compare_button.pack(side="left", padx=(0, 6))
        self.export_button = ttk.Button(toolbar,text="Save JSON report", command=self.export, state="disabled")
        self.export_button.pack(side="left")
        ttk.Label(toolbar,text="Report:", style="Muted.TLabel").pack(side="right", padx=(8,0))
        language = ttk.Combobox(toolbar, values=("en","ru"), textvariable=self.lang, state="readonly", width=5)
        language.pack(side="right")
        language.bind("<<ComboboxSelected>>", lambda _: self.refresh_report())
        self.summary_label = ttk.Label(frame,textvariable=self.summary,style="Kicker.TLabel")
        self.summary_label.pack(anchor="w", pady=(0,6))
        splitter=ttk.Panedwindow(frame, orient="vertical")
        splitter.pack(fill="both",expand=True)
        table_frame=ttk.Frame(splitter,style="Card.TFrame")
        splitter.add(table_frame,weight=3)
        self.table=ttk.Treeview(table_frame,show="headings",columns=("kind","category","name"),height=7)
        for key,label,width in (("kind","Change",110),("category","Category",145),("name","Name",440)):
            self.table.heading(key,text=label)
            self.table.column(key,width=width,minwidth=60,stretch=key=="name")
        self.table.tag_configure("added",foreground="#79d6ac")
        self.table.tag_configure("removed",foreground="#f1ad93")
        self.table.tag_configure("changed",foreground="#a5cbff")
        scroll=ttk.Scrollbar(table_frame,command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        self.table.pack(side="left",fill="both",expand=True)
        self.table.bind("<<TreeviewSelect>>",self.select_change)
        details=ttk.Frame(splitter,style="Card.TFrame",padding=(10,8))
        splitter.add(details,weight=2)
        ttk.Label(details,text="Details",style="Card.TLabel").pack(anchor="w")
        self.text = tk.Text(details, wrap="word", state="disabled", font=("Consolas", 10), background=PANEL,foreground=TEXT,insertbackground=TEXT, relief="flat", height=5, padx=4,pady=4, highlightthickness=0)
        bar = ttk.Scrollbar(details, command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        ttk.Label(frame,textvariable=self.status,style="Muted.TLabel").pack(anchor="w",pady=(10,0))
        self.write_details("Choose two local snapshot files, or capture a baseline first.")
        root.protocol("WM_DELETE_WINDOW", self.close)

    def _theme(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".",background=BG,foreground=TEXT,font=("Segoe UI",10))
        style.configure("Card.TFrame",background=PANEL)
        style.configure("Card.TLabel",background=PANEL,foreground=TEXT)
        style.configure("Title.TLabel",font=("Segoe UI",24,"bold"),foreground=TEXT)
        style.configure("Kicker.TLabel",font=("Segoe UI",10,"bold"),foreground="#77adff")
        style.configure("Muted.TLabel",foreground=MUTED)
        style.configure("TButton",background=PANEL,foreground=TEXT,bordercolor=BORDER,padding=(10,7),relief="flat")
        style.map("TButton",background=[("active","#29384b"),("disabled",BG)],foreground=[("disabled",MUTED)])
        style.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor=ACCENT)
        style.map("Accent.TButton",background=[("active","#438eed"),("disabled","#38546f")])
        style.configure("TEntry",fieldbackground="#101620",foreground=TEXT,insertcolor=TEXT,bordercolor=BORDER,padding=6)
        style.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT,arrowcolor=TEXT)
        style.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",TEXT)])
        style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=TEXT,bordercolor=BORDER,rowheight=29)
        style.configure("Treeview.Heading",background="#263345",foreground=TEXT,font=("Segoe UI",10,"bold"),padding=5)
        style.map("Treeview",background=[("selected","#344d6b")],foreground=[("selected",TEXT)])
        style.configure("TPanedwindow",background=BG)

    def write_details(self, text: str) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.configure(state="disabled")

    def pick(self, variable: tk.StringVar) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSON inventory","*.json"),("All files","*.*")])
        if path:
            variable.set(path)

    def capture(self) -> None:
        chosen = filedialog.asksaveasfilename(defaultextension=".snapshot.json", filetypes=[("JSON snapshot","*.json")])
        if not chosen:
            return
        path = Path(chosen)
        if path.exists():
            messagebox.showwarning("ChangeJournal", "Choose a new file; existing files are never overwritten.")
            return
        self.capture_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.status.set("Collecting read-only inventory…")
        results: queue.Queue = queue.Queue()
        cancel = threading.Event()
        self.cancel_event = cancel
        def work() -> None:
            try:
                snap = capture_windows(cancel)
                if cancel.is_set():
                    raise RuntimeError("Inventory cancelled")
                save_new(snap, path)
                results.put((True, path))
            except Exception as exc:
                results.put((False, str(exc)))
        def poll() -> None:
            try:
                ok, value = results.get_nowait()
            except queue.Empty:
                self.root.after(150, poll)
                return
            self.capture_button.configure(state="normal")
            self.cancel_button.configure(state="disabled")
            self.cancel_event=None
            if ok:
                (self.after if self.before.get() else self.before).set(str(value))
                self.status.set("Snapshot saved")
            else:
                self.status.set(value)
                if value!="Inventory cancelled":
                    messagebox.showerror("ChangeJournal", value)
        threading.Thread(target=work, daemon=True).start()
        self.root.after(150, poll)

    def cancel_capture(self) -> None:
        if self.cancel_event is not None:
            self.cancel_event.set()
            self.cancel_button.configure(state="disabled")
            self.status.set("Cancelling collector…")

    def close(self) -> None:
        if self.cancel_event is not None:
            self.cancel_capture()
            self.root.after(200,self.close_when_idle)
        else:
            self.root.destroy()

    def close_when_idle(self) -> None:
        if self.cancel_event is None:
            self.root.destroy()
        else:
            self.root.after(200,self.close_when_idle)

    def do_compare(self) -> None:
        try:
            if not self.before.get() or not self.after.get():
                raise ValueError("Choose both inventory files.")
            self.report=compare(load(Path(self.before.get())), load(Path(self.after.get())))
            self.refresh_report()
            self.export_button.configure(state="normal")
            self.status.set("Comparison complete  •  Evidence, not proof of cause")
        except Exception as exc:
            messagebox.showerror("ChangeJournal", str(exc))

    def refresh_report(self) -> None:
        if self.report is None:
            return
        self.table.delete(*self.table.get_children())
        changes=self.report["changes"]
        labels={"added":"Добавлено","removed":"Не найдено","changed":"Изменено"}
        cats={"os":"Windows","software":"Программы","drivers":"Драйверы","updates":"Обновления","startup":"Автозагрузка","settings":"Настройки"}
        ru=self.lang.get()=="ru"
        for index,row in enumerate(changes):
            self.table.insert("","end",iid=str(index),values=(labels[row["kind"]] if ru else row["kind"].title(),cats[row["category"]] if ru else row["category"].title(),row["name"]),tags=(row["kind"],))
        totals={k:sum(r["kind"]==k for r in changes) for k in ("added","removed","changed")}
        self.summary.set(f"{len(changes)} CHANGES   |   +{totals['added']} ADDED   −{totals['removed']} MISSING   ~{totals['changed']} MODIFIED   |   {len(self.report['skipped'])} SKIPPED")
        self.write_details(render(self.report,self.lang.get()))

    def select_change(self, _event=None) -> None:
        selection=self.table.selection()
        if selection and self.report:
            change=self.report["changes"][int(selection[0])]
            one=dict(self.report,changes=[change],skipped=[])
            self.write_details(render(one,self.lang.get()))

    def export(self) -> None:
        if self.report is None:
            return
        selected=filedialog.asksaveasfilename(defaultextension=".report.json",filetypes=[("JSON report","*.json")])
        if selected:
            try:
                save_new(self.report,Path(selected))
                self.status.set("Report saved  •  Review names before sharing")
            except Exception as exc:
                messagebox.showerror("ChangeJournal",str(exc))

def main() -> None:
    root = tk.Tk()
    Window(root)
    root.mainloop()

if __name__ == "__main__":
    main()
