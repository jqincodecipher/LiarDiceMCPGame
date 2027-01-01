import random
import os

class Player:
    """
    Represents a player in the Liar's Dice game.
    """
    def __init__(self, name):
        self.name = name
        self.dice_count = 5
        self.dice = []

    def roll_dice(self):
        """
        Rolls the player's dice.
        """
        self.dice = [random.randint(1, 6) for _ in range(self.dice_count)]

    def lose_die(self):
        """
        Removes a die from the player's hand.
        """
        if self.dice_count > 0:
            self.dice_count -= 1

class LiarsDiceGame:
    """
    Manages the Liar's Dice game logic and command-prompt interface.
    """
    def __init__(self, num_players):
        self.players = [Player(f"Player {i+1}") for i in range(num_players)]
        self.current_player_index = 0
        self.current_bid = None

    def clear_screen(self):
        """
        Clears the command prompt screen.
        """
        os.system('cls' if os.name == 'nt' else 'clear')

    def get_total_dice_in_play(self):
        """
        Gets the total number of dice currently in the game.
        """
        return sum(player.dice_count for player in self.players)

    def play_round(self):
        """
        Manages a single round of the game.
        """
        for player in self.players:
            player.roll_dice()

        self.current_bid = None
        turn_order = self.get_turn_order()

        while True:
            current_player = turn_order[self.current_player_index]
            self.clear_screen()
            print("--- Liar's Dice ---")
            print(f"Total dice in play: {self.get_total_dice_in_play()}")
            for p in self.players:
                print(f"{p.name} has {p.dice_count} dice.")
            print("-" * 20)

            print(f"\nIt's {current_player.name}'s turn.")
            print(f"Your dice: {current_player.dice}")

            if self.current_bid:
                print(f"\nCurrent bid is: {self.current_bid[0]} x {self.current_bid[1]}'s")
                action = input("What would you like to do? ('bid' or 'challenge'): ").lower()
            else:
                action = 'bid'

            if action == 'bid':
                new_bid = self.get_player_bid()
                if self.is_valid_bid(new_bid):
                    self.current_bid = new_bid
                    self.current_player_index = (self.current_player_index + 1) % len(turn_order)
                else:
                    print("Invalid bid. Your bid must be higher than the current bid.")
                    input("Press Enter to try again.")
            elif action == 'challenge':
                self.resolve_challenge(turn_order)
                break
            else:
                print("Invalid action.")
                input("Press Enter to continue.")

    def get_turn_order(self):
        """
        Determines the order of play for the current round.
        """
        return self.players[self.current_player_index:] + self.players[:self.current_player_index]

    def get_player_bid(self):
        """
        Gets a bid from the current player.
        """
        while True:
            try:
                quantity = int(input("Enter the quantity for your bid: "))
                face = int(input("Enter the face value for your bid (1-6): "))
                if 1 <= face <= 6 and quantity > 0:
                    return quantity, face
                else:
                    print("Invalid input. Please enter a valid quantity and face value.")
            except ValueError:
                print("Invalid input. Please enter numbers.")

    def is_valid_bid(self, new_bid):
        """
        Checks if a new bid is higher than the current bid.
        """
        if self.current_bid is None:
            return True

        new_quantity, new_face = new_bid
        current_quantity, current_face = self.current_bid

        if new_quantity > current_quantity:
            return True
        if new_quantity == current_quantity and new_face > current_face:
            return True

        return False

    def resolve_challenge(self, turn_order):
        """
        Resolves a challenge by counting the dice and determining the loser.
        """
        bid_quantity, bid_face = self.current_bid
        all_dice = [die for player in self.players for die in player.dice]
        actual_count = all_dice.count(bid_face) + all_dice.count(1)

        self.clear_screen()
        print("--- Challenge Results ---")
        for player in self.players:
            print(f"{player.name}'s dice: {player.dice}")
        print("-" * 20)

        print(f"The bid was {bid_quantity} x {bid_face}'s.")
        print(f"The actual count of {bid_face}'s (with 1s as wild) is: {actual_count}")

        bidder_index_in_turn_order = (self.current_player_index - 1 + len(turn_order)) % len(turn_order)
        bidder = turn_order[bidder_index_in_turn_order]
        challenger = turn_order[self.current_player_index]

        if actual_count >= bid_quantity:
            print(f"\nThe bid was TRUE! {challenger.name} loses a die.")
            challenger.lose_die()
            self.current_player_index = self.players.index(challenger)
        else:
            print(f"\nThe bid was a LIE! {bidder.name} loses a die.")
            bidder.lose_die()
            self.current_player_index = self.players.index(bidder)

        input("\nPress Enter to continue.")

    def start_game(self):
        """
        Starts and runs the main game loop.
        """
        while len(self.players) > 1:
            self.play_round()
            self.players = [player for player in self.players if player.dice_count > 0]

        if self.players:
            print(f"\nCongratulations {self.players[0].name}, you are the winner!")
        else:
            print("\nGame over! There are no winners.")

if __name__ == "__main__":
    while True:
        try:
            num_of_players = int(input("Enter the number of players (2 or more): "))
            if num_of_players >= 2:
                break
            else:
                print("A minimum of 2 players is required.")
        except ValueError:
            print("Invalid input. Please enter a number.")

    game = LiarsDiceGame(num_of_players)
    game.start_game()