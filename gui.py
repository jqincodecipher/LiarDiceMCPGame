import tkinter as tk
from tkinter import messagebox
from LiarDice import LiarsDiceGame


class LiarDiceGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Liar's Dice")
        self.geometry("600x420")

        self.game = None

        # Start frame
        start_frame = tk.Frame(self)
        start_frame.pack(pady=10)

        tk.Label(start_frame, text="Number of players:").grid(row=0, column=0, padx=5)
        self.num_players_var = tk.IntVar(value=2)
        tk.Spinbox(start_frame, from_=2, to=8, width=5, textvariable=self.num_players_var).grid(row=0, column=1)
        tk.Button(start_frame, text="Start Game", command=self.start_game).grid(row=0, column=2, padx=8)

        # Game area
        self.status_label = tk.Label(self, text="Welcome to Liar's Dice", font=(None, 12))
        self.status_label.pack(pady=6)

        info_frame = tk.Frame(self)
        info_frame.pack(pady=6, fill=tk.X)

        self.players_text = tk.StringVar()
        tk.Label(info_frame, textvariable=self.players_text, justify=tk.LEFT).pack(anchor=tk.W)

        self.current_bid_text = tk.StringVar()
        tk.Label(info_frame, textvariable=self.current_bid_text).pack(anchor=tk.W)

        # Current player area
        turn_frame = tk.Frame(self, relief=tk.RIDGE, bd=2)
        turn_frame.pack(pady=6, fill=tk.X, padx=8)

        tk.Label(turn_frame, text="Current Player:").grid(row=0, column=0, sticky=tk.W, padx=6)
        self.current_player_text = tk.StringVar()
        tk.Label(turn_frame, textvariable=self.current_player_text).grid(row=0, column=1, sticky=tk.W)

        tk.Label(turn_frame, text="Your dice:").grid(row=1, column=0, sticky=tk.W, padx=6)
        self.dice_text = tk.StringVar()
        tk.Label(turn_frame, textvariable=self.dice_text).grid(row=1, column=1, sticky=tk.W)

        # Bid controls
        bid_frame = tk.Frame(self)
        bid_frame.pack(pady=8)

        tk.Label(bid_frame, text="Quantity:").grid(row=0, column=0)
        self.bid_qty_var = tk.IntVar(value=1)
        self.qty_spin = tk.Spinbox(bid_frame, from_=1, to=20, width=5, textvariable=self.bid_qty_var)
        self.qty_spin.grid(row=0, column=1, padx=6)

        tk.Label(bid_frame, text="Face:").grid(row=0, column=2)
        self.bid_face_var = tk.IntVar(value=1)
        tk.OptionMenu(bid_frame, self.bid_face_var, *range(1, 7)).grid(row=0, column=3, padx=6)

        tk.Button(bid_frame, text="Bid", command=self.make_bid).grid(row=0, column=4, padx=6)
        self.challenge_btn = tk.Button(bid_frame, text="Challenge", command=self.challenge)
        self.challenge_btn.grid(row=0, column=5, padx=6)

        # Disable controls until game starts
        self.set_controls_state('disabled')

    def set_controls_state(self, state):
        self.qty_spin.config(state=state)
        self.challenge_btn.config(state=state)

    def start_game(self):
        n = max(2, int(self.num_players_var.get()))
        self.game = LiarsDiceGame(n)
        self.new_round()
        self.set_controls_state('normal')

    def new_round(self):
        # Roll dice for all active players
        for p in self.game.players:
            p.roll_dice()

        self.game.current_bid = None
        # ensure current player index valid
        if self.game.current_player_index >= len(self.game.players):
            self.game.current_player_index = 0

        self.update_ui()

    def update_ui(self):
        players_info = []
        for p in self.game.players:
            players_info.append(f"{p.name}: {p.dice_count} dice")
        self.players_text.set("Players: " + ", ".join(players_info))

        if self.game.current_bid:
            qty, face = self.game.current_bid
            self.current_bid_text.set(f"Current bid: {qty} x {face}'s (1s are wild)")
            self.challenge_btn.config(state='normal')
        else:
            self.current_bid_text.set("No bid yet")
            self.challenge_btn.config(state='disabled')

        cp = self.game.players[self.game.current_player_index]
        self.current_player_text.set(cp.name)
        self.dice_text.set(str(cp.dice))

    def make_bid(self):
        qty = int(self.bid_qty_var.get())
        face = int(self.bid_face_var.get())
        new_bid = (qty, face)
        if self.game.is_valid_bid(new_bid):
            self.game.current_bid = new_bid
            # advance to next active player
            self.advance_turn()
            self.update_ui()
        else:
            messagebox.showerror("Invalid Bid", "Your bid must be higher than the current bid.")

    def advance_turn(self):
        if not self.game.players:
            return
        next_index = (self.game.current_player_index + 1) % len(self.game.players)
        self.game.current_player_index = next_index

    def challenge(self):
        if not self.game.current_bid:
            return
        qty, face = self.game.current_bid
        all_dice = [die for player in self.game.players for die in player.dice]
        actual_count = sum(1 for d in all_dice if d == face or d == 1)

        bidder_index = (self.game.current_player_index - 1) % len(self.game.players)
        bidder = self.game.players[bidder_index]
        challenger = self.game.players[self.game.current_player_index]

        if actual_count >= qty:
            # bid true, challenger loses die
            challenger.lose_die()
            result_text = f"Bid TRUE ({actual_count}). {challenger.name} loses a die."
            loser = challenger
        else:
            bidder.lose_die()
            result_text = f"Bid LIE ({actual_count}). {bidder.name} loses a die."
            loser = bidder

        # remove eliminated players
        self.game.players = [p for p in self.game.players if p.dice_count > 0]

        if len(self.game.players) == 1:
            winner = self.game.players[0]
            messagebox.showinfo("Game Over", f"{result_text}\n\n{winner.name} wins!")
            self.set_controls_state('disabled')
            self.current_bid_text.set('')
            self.players_text.set(f"Winner: {winner.name}")
            return

        # set current_player_index to index of loser if still in players, else 0
        try:
            self.game.current_player_index = self.game.players.index(loser)
        except ValueError:
            self.game.current_player_index = 0

        messagebox.showinfo("Challenge Result", result_text)
        # start next round
        self.new_round()


if __name__ == "__main__":
    app = LiarDiceGUI()
    app.mainloop()
