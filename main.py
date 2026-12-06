"""Restaurant Ordering System - start here: python main.py"""
from restaurant import admin
from restaurant import customer
from restaurant import ui


def main():
    while True:
        ui.title("RESTAURANT SYSTEM")
        ui.menu(
            [
                ("1", "Customer"),
                ("2", "Admin"),
                ("0", "Exit"),
            ]
        )

        choice = ui.ask("Choose role: ").strip()

        if choice == "1":
            customer.customer_menu()
        elif choice == "2":
            admin.main(standalone=False)
        elif choice == "0":
            print("Goodbye!")
            break
        else:
            ui.error("Invalid choice.")


if __name__ == "__main__":
    ui.run(main)
