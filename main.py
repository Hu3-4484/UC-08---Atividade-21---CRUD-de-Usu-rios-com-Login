import sqlite3
import os
from kivy.app import App
from kivy.lang import Builder
from kivy.properties import ObjectProperty, StringProperty, NumericProperty, ListProperty
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
import hashlib

DB_FILENAME = "usuarios.db"

def hash_password(password: str) -> str:
    # Simples hashing sha256 (não salgar para simplicidade; em produção use salt+pbkdf2)
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

class Database:
    def __init__(self, db_path=DB_FILENAME):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.create_table()

    def create_table(self):
        c = self.conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                senha TEXT NOT NULL
            );
        """)
        self.conn.commit()

    def add_user(self, nome, email, senha_hashed):
        c = self.conn.cursor()
        try:
            c.execute("INSERT INTO usuarios (nome, email, senha) VALUES (?, ?, ?);",
                      (nome, email, senha_hashed))
            self.conn.commit()
            return c.lastrowid
        except sqlite3.IntegrityError:
            return None  # email duplicado

    def get_all_users(self, order_by=None, search_text=None):
        c = self.conn.cursor()
        base = "SELECT id, nome, email FROM usuarios"
        params = []
        if search_text:
            base += " WHERE nome LIKE ? OR email LIKE ?"
            params.extend([f"%{search_text}%", f"%{search_text}%"])
        if order_by in ("nome", "email"):
            base += f" ORDER BY {order_by} COLLATE NOCASE"
        else:
            base += " ORDER BY id"
        c.execute(base, params)
        return c.fetchall()

    def get_user_by_email(self, email):
        c = self.conn.cursor()
        c.execute("SELECT id, nome, email, senha FROM usuarios WHERE email = ?;", (email,))
        return c.fetchone()

    def get_user_by_id(self, user_id):
        c = self.conn.cursor()
        c.execute("SELECT id, nome, email, senha FROM usuarios WHERE id = ?;", (user_id,))
        return c.fetchone()

    def update_user(self, user_id, nome, email, senha_hashed=None):
        c = self.conn.cursor()
        try:
            if senha_hashed:
                c.execute("UPDATE usuarios SET nome = ?, email = ?, senha = ? WHERE id = ?;",
                          (nome, email, senha_hashed, user_id))
            else:
                c.execute("UPDATE usuarios SET nome = ?, email = ? WHERE id = ?;",
                          (nome, email, user_id))
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False  # email duplicado

    def delete_user(self, user_id):
        c = self.conn.cursor()
        c.execute("DELETE FROM usuarios WHERE id = ?;", (user_id,))
        self.conn.commit()
        return c.rowcount > 0

    def validate_credentials(self, email, senha_hashed):
        c = self.conn.cursor()
        c.execute("SELECT id, nome FROM usuarios WHERE email = ? AND senha = ?;",
                  (email, senha_hashed))
        return c.fetchone()

    def reset_password(self, email, senha_hashed):
        c = self.conn.cursor()
        c.execute("UPDATE usuarios SET senha = ? WHERE email = ?;", (senha_hashed, email))
        self.conn.commit()
        return c.rowcount > 0

db = Database()

# -----------------------
# Screens
# -----------------------
class LoginScreen(Screen):
    email_input = ObjectProperty(None)
    senha_input = ObjectProperty(None)
    info_label = ObjectProperty(None)

    def login(self):
        email = self.email_input.text.strip()
        senha = self.senha_input.text
        if not email or not senha:
            self.show_popup("Erro", "Preencha email e senha.")
            return
        user = db.validate_credentials(email, hash_password(senha))
        if user:
            user_id, nome = user
            self.manager.get_screen('welcome').welcome_label.text = f"Bem-vindo, {nome}!"
            self.email_input.text = ""
            self.senha_input.text = ""
            self.manager.current = 'welcome'
        else:
            self.show_popup("Erro", "Credenciais incorretas.")

    def go_register(self):
        self.manager.current = 'register'

    def go_reset(self):
        self.manager.current = 'reset'

    def show_popup(self, title, message):
        p = Popup(title=title, content=BoxLayout(), size_hint=(.8, .4))
        p.content.add_widget(Builder.load_string(f'''
BoxLayout:
    orientation: 'vertical'
    Label:
        text: "{message}"
    Button:
        text: "OK"
        size_hint_y: None
        height: '40dp'
        on_release: app.root.get_screen('login').dismiss_popup()
'''))
        p.open()
        self._popup = p

    def dismiss_popup(self):
        if hasattr(self, '_popup'):
            self._popup.dismiss()

class RegisterScreen(Screen):
    nome_input = ObjectProperty(None)
    email_input = ObjectProperty(None)
    senha_input = ObjectProperty(None)
    senha_confirm_input = ObjectProperty(None)

    def salvar(self):
        nome = self.nome_input.text.strip()
        email = self.email_input.text.strip()
        senha = self.senha_input.text
        senha_conf = self.senha_confirm_input.text
        if not nome or not email or not senha or not senha_conf:
            self.show_popup("Erro", "Preencha todos os campos.")
            return
        if senha != senha_conf:
            self.show_popup("Erro", "Senhas não conferem.")
            return
        hashed = hash_password(senha)
        uid = db.add_user(nome, email, hashed)
        if uid is None:
            self.show_popup("Erro", "Email já cadastrado.")
            return
        self.show_simple("Sucesso", "Usuário cadastrado.")
        # limpar
        self.nome_input.text = ""
        self.email_input.text = ""
        self.senha_input.text = ""
        self.senha_confirm_input.text = ""
        # voltar à listagem automaticamente para checar
        self.manager.get_screen('list').refresh_list()
        self.manager.current = 'list'

    def show_popup(self, title, message):
        popup = Popup(title=title,
                      content=Builder.load_string(f'''
BoxLayout:
    orientation: 'vertical'
    Label:
        text: "{message}"
    Button:
        text: "OK"
        size_hint_y: None
        height: '40dp'
        on_release: app.root.get_screen('register').dismiss_popup()
'''),
                      size_hint=(.8, .4))
        popup.open()
        self._popup = popup

    def dismiss_popup(self):
        if hasattr(self, '_popup'):
            self._popup.dismiss()

    def show_simple(self, title, message):
        popup = Popup(title=title,
                      content=Builder.load_string(f'''
BoxLayout:
    orientation: 'vertical'
    Label:
        text: "{message}"
    Button:
        text: "OK"
        size_hint_y: None
        height: '40dp'
        on_release: app.root.get_screen('register').dismiss_popup()
'''),
                      size_hint=(.8, .4))
        popup.open()
        self._popup = popup

class ListScreen(Screen):
    search_input = ObjectProperty(None)
    sort_spinner = ObjectProperty(None)
    list_container = ObjectProperty(None)

    def on_pre_enter(self):
        # atualizar lista ao entrar
        self.refresh_list()

    def refresh_list(self):
        search = self.search_input.text.strip() if self.search_input else ""
        order_by = None
        if self.sort_spinner:
            val = self.sort_spinner.text
            if val == "Nome":
                order_by = "nome"
            elif val == "Email":
                order_by = "email"
        users = db.get_all_users(order_by=order_by, search_text=search if search else None)
        container = self.ids.list_container
        container.clear_widgets()
        for u in users:
            uid, nome, email = u
            row = Builder.load_string(f'''
BoxLayout:
    size_hint_y: None
    height: '48dp'
    spacing: '8dp'
    padding: [8,4,8,4]
    Label:
        text: "{nome}"
        size_hint_x: .4
    Label:
        text: "{email}"
        size_hint_x: .4
    Button:
        text: "Editar"
        size_hint_x: .1
        on_release: app.root.get_screen('list').open_edit({uid})
    Button:
        text: "Excluir"
        size_hint_x: .1
        on_release: app.root.get_screen('list').confirm_delete({uid}, "{nome}")
''')
            container.add_widget(row)

    def open_register(self):
        self.manager.current = 'register'

    def open_edit(self, user_id):
        edit_screen = self.manager.get_screen('edit')
        edit_screen.load_user(user_id)
        self.manager.current = 'edit'

    def confirm_delete(self, user_id, nome):
        # popup de confirmação
        content = Builder.load_string(f'''
BoxLayout:
    orientation: 'vertical'
    Label:
        text: "Excluir {nome}? Esta ação é irreversível."
    BoxLayout:
        size_hint_y: None
        height: '40dp'
        spacing: 8
        Button:
            text: "Cancelar"
            on_release: app.root.get_screen('list').dismiss_confirm()
        Button:
            text: "Excluir"
            on_release: app.root.get_screen('list').do_delete({user_id})
''')
        popup = Popup(title="Confirmação", content=content, size_hint=(.9, .4))
        popup.open()
        self._confirm_popup = popup

    def dismiss_confirm(self):
        if hasattr(self, '_confirm_popup'):
            self._confirm_popup.dismiss()

    def do_delete(self, user_id):
        self.dismiss_confirm()
        ok = db.delete_user(user_id)
        if ok:
            p = Popup(title="Sucesso", content=Builder.load_string('''
BoxLayout:
    orientation: 'vertical'
    Label:
        text: "Usuário excluído."
    Button:
        text: "OK"
        size_hint_y: None
        height: '40dp'
        on_release: app.root.get_screen('list').dismiss_message()
'''), size_hint=(.8, .4))
            p.open()
            self._msg = p
            self.refresh_list()
        else:
            self.show_message("Erro", "Não foi possível excluir.")

    def dismiss_message(self):
        if hasattr(self, '_msg'):
            self._msg.dismiss()

    def show_message(self, title, text):
        p = Popup(title=title, content=Builder.load_string(f'''
BoxLayout:
    orientation: 'vertical'
    Label:
        text: "{text}"
    Button:
        text: "OK"
        size_hint_y: None
        height: '40dp'
        on_release: app.root.get_screen('list').dismiss_message()
'''), size_hint=(.8, .4))
        p.open()
        self._msg = p

class EditScreen(Screen):
    user_id = NumericProperty(None)
    nome_input = ObjectProperty(None)
    email_input = ObjectProperty(None)
    senha_input = ObjectProperty(None)
    senha_confirm_input = ObjectProperty(None)

    def load_user(self, user_id):
        self.user_id = user_id
        row = db.get_user_by_id(user_id)
        if row:
            _, nome, email, _ = row
            self.nome_input.text = nome
            self.email_input.text = email
            self.senha_input.text = ""
            self.senha_confirm_input.text = ""
        else:
            self.show_popup("Erro", "Usuário não encontrado.")
            self.manager.current = 'list'

    def salvar(self):
        nome = self.nome_input.text.strip()
        email = self.email_input.text.strip()
        senha = self.senha_input.text
        senha_conf = self.senha_confirm_input.text
        if not nome or not email:
            self.show_popup("Erro", "Nome e email são obrigatórios.")
            return
        senha_hashed = None
        if senha or senha_conf:
            if senha != senha_conf:
                self.show_popup("Erro", "Senhas não conferem.")
                return
            senha_hashed = hash_password(senha)
        ok = db.update_user(self.user_id, nome, email, senha_hashed)
        if ok:
            self.show_popup("Sucesso", "Dados atualizados.")
            self.manager.get_screen('list').refresh_list()
            self.manager.current = 'list'
        else:
            self.show_popup("Erro", "Email já existe para outro usuário.")

    def show_popup(self, title, message):
        popup = Popup(title=title,
                      content=Builder.load_string(f'''
BoxLayout:
    orientation: 'vertical'
    Label:
        text: "{message}"
    Button:
        text: "OK"
        size_hint_y: None
        height: '40dp'
        on_release: app.root.get_screen('edit').dismiss_popup()
'''),
                      size_hint=(.8, .4))
        popup.open()
        self._popup = popup

    def dismiss_popup(self):
        if hasattr(self, '_popup'):
            self._popup.dismiss()

class WelcomeScreen(Screen):
    welcome_label = ObjectProperty(None)

    def logout(self):
        self.manager.current = 'login'

class ResetScreen(Screen):
    email_input = ObjectProperty(None)
    senha_input = ObjectProperty(None)
    senha_confirm_input = ObjectProperty(None)

    def reset_password(self):
        email = self.email_input.text.strip()
        senha = self.senha_input.text
        senha_conf = self.senha_confirm_input.text
        if not email or not senha or not senha_conf:
            self.show_popup("Erro", "Preencha todos os campos.")
            return
        if senha != senha_conf:
            self.show_popup("Erro", "Senhas não conferem.")
            return
        user = db.get_user_by_email(email)
        if not user:
            self.show_popup("Erro", "Email não encontrado.")
            return
        ok = db.reset_password(email, hash_password(senha))
        if ok:
            self.show_popup("Sucesso", "Senha atualizada.")
            self.email_input.text = ""
            self.senha_input.text = ""
            self.senha_confirm_input.text = ""
            self.manager.current = 'login'
        else:
            self.show_popup("Erro", "Falha ao atualizar senha.")

    def show_popup(self, title, message):
        popup = Popup(title=title,
                      content=Builder.load_string(f'''
BoxLayout:
    orientation: 'vertical'
    Label:
        text: "{message}"
    Button:
        text: "OK"
        size_hint_y: None
        height: '40dp'
        on_release: app.root.get_screen('reset').dismiss_popup()
'''),
                      size_hint=(.8, .4))
        popup.open()
        self._popup = popup

    def dismiss_popup(self):
        if hasattr(self, '_popup'):
            self._popup.dismiss()

class RootWidget(ScreenManager):
    pass

KV = Builder.load_file("usuarios.kv")

class UsuariosApp(App):
    def build(self):
        return KV

if __name__ == '__main__':
    UsuariosApp().run()
