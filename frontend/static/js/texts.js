// frontend/static/js/texts.js
// Все текстовые сообщения приложения

const TEXTS = {
    // Общие
    common: {
        hello: "Привет",
        testUser: "Test User",
        processing: "Processing...",
        error: "Ошибка",
        success: "Успешно",
        cancel: "Отмена",
        continue: "Продолжить"
    },

    // Методы сопоставления
    methods: {
        selectLabel: "Выберите метод сопоставления:",
        photo: "Метод через Фото",
        google: "Метод через Google Drive"
    },

    // Загрузка файлов - Метод через фото
    upload: {
        title: "Загрузка для сопоставления сотрудников",
        photoDragDrop: "Перетащите фото сюда или кликните",
        excelDragDrop: "Перетащите Excel файл сотрудников сюда",
        photoClicked: "📸 Photo zone CLICKED!",
        excelClicked: "📊 Excel zone CLICKED!",
        moreFiles: "+ ещё"
    },

    // Загрузка файлов - Google Drive метод
    google: {
        linksTitle: "Метод через Google Drive",
        linksDragDrop: "Excel с ссылками на фото",
        excelDragDrop: "Excel файл сотрудников",
        linksClicked: "🔗 Google Links zone CLICKED!",
        excelClicked: "🔗 Google Excel zone CLICKED!"
    },

    // Кнопки
    buttons: {
        runMatching: "Сопоставить",
        runGoogleMatching: "Сопоставить (Google Drive)",
        enabled: "✅ Button ENABLED",
        googleEnabled: "✅ Google Button ENABLED"
    },

    // Alerts и Confirms
    alerts: {
        uploadBothFiles: "Загрузите фото и Excel файл!",
        uploadGoogleFiles: "Загрузите оба Excel файла!",
        invalidExcel: "Пожалуйста, загрузите файл Excel (.xls или .xlsx)",
        serverError: "Ошибка сервера",
        networkError: "Не удалось подключиться к серверу",
        processingComplete: "Обработка завершена!"
    },

    // Предупреждения при переключении метода
    methodSwitch: {
        title: "⚠️ Внимание!",
        photoToGoogle: "У вас есть загруженные файлы в методе 'Через Фото'.\nПри переключении все файлы будут удалены.\n\nПродолжить?",
        googleToPhoto: "У вас есть загруженные файлы в методе 'Google Drive'.\nПри переключении все файлы будут удалены.\n\nПродолжить?",
        cancelled: "❌ Method switch cancelled",
        switchedToPhoto: "📸 Switched to: Photo method",
        switchedToGoogle: "🔗 Switched to: Google Drive method"
    },

    // Результаты сопоставления
    results: {
        success: "Успешно сопоставлено!",
        matched: "Матчей",
        total: "Всего",
        googleSuccess: "Успешно!",
        result: "Результат"
    },

    // Логи консоли
    console: {
        domLoaded: "✅ DOM loaded!",
        photoZone: "Photo zone:",
        excelZone: "Excel zone:",
        allListeners: "✅ All event listeners attached!",
        filesCleared: "🗑️ Files cleared",
        addingPhotos: "📸 Adding photos:",
        addingExcel: "📊 Adding Excel",
        sendingRequest: "📤 Sending via XMLHttpRequest...",
        sendingGoogle: "📤 Sending Google method via XMLHttpRequest...",
        responseReceived: "📥 Response received, status:",
        googleResponse: "📥 Google response received, status:",
        successResponse: "✅ Success!",
        googleSuccessResponse: "✅ Google Success!",
        serverError: "❌ Server error:",
        networkError: "❌ Network error",
        photoInputChanged: "📸 INPUT CHANGED:",
        excelInputChanged: "📊 EXCEL INPUT CHANGED",
        photoDropped: "📸 DROPPED:",
        excelDropped: "📊 EXCEL DROPPED:",
        googleLinksDropped: "🔗 Google Links DROPPED:",
        googleExcelDropped: "🔗 Google Excel DROPPED:",
        googleLinksInput: "🔗 Google Links INPUT:",
        googleExcelInput: "🔗 Google Excel INPUT:",
        addedPhoto: "Added photo:",
        runMatchingClicked: "🚀 RUN MATCHING clicked!",
        runGoogleClicked: "🚀 RUN GOOGLE MATCHING clicked!"
    },

    // Меню
    menu: {
        title: "Меню",
        matching: "Сопоставление сотрудников",
        upload: "Загрузка сопоставленных файлов"
    },

    // История
    history: {
        title: "История операций",
        session: "Session",
        type: "Type",
        status: "Status",
        matchedPercent: "Совпадение %",
        files: "Files",
        download: "Download"
    },

    // Сводка результатов
    summary: {
        title: "Сводка результатов",
        totalPhotos: "Всего фото",
        totalEmployees: "Всего сотрудников",
        matched: "Сопоставлено",
        notFound: "Не найдено",
        errors: "Ошибки",
        avgMatch: "Средний процент сопоставления"
    },

    // Результаты сопоставления
    results: {
        title: "Результаты сопоставления",
        employeeId: "Employee ID",
        fioExcel: "ФИО Excel",
        fioPhoto: "ФИО Photo",
        fioSystem: "ФИО System",
        matchPercent: "% совпадения",
        status: "Статус",
        actions: "Действия",
        filterAll: "Все",
        filterMatched: "Сопоставлено",
        filterNotMatched: "Не сопоставлено",
        filterError: "Ошибки",
        showing: "Показано",
        of: "из",
        prev: "Назад",
        next: "Вперёд",
        statusMatched: "Сопоставлено",
        statusNotMatched: "Не найдено",
        statusError: "Ошибка",
        viewPhoto: "Просмотр"
    }
};

// Экспортируем для использования в других файлах
if (typeof module !== 'undefined' && module.exports) {
    module.exports = TEXTS;
}