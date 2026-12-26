print("================================")
print("       AI PHOTO EXPERT")
print("================================")

name = input("Как тебя зовут? ")

print(f"Привет, {name}!")
print("Добро пожаловать в AI Photo Expert!")

print("Выбери, что хочешь сделать:")
print("1. Анализ фотографии")
print("2. Подбор стиля")
print("3. Настройка камеры")
print("4. Создание образа")

choice = input("Твой выбор: ")

if choice == "1":
    print("Запускаем анализ фотографии!")
elif choice == "2":
    print("Подбираем стиль!")
elif choice == "3":
    print("Настраиваем камеру!")
elif choice == "4":
    print("Создаём образ!")
else:
    print("Неверный выбор!")
