function showView(viewId) {
    document.querySelectorAll('.view').forEach(view => {
        view.classList.add('hidden');
    });
    document.getElementById(viewId).classList.remove('hidden');

    if (viewId === 'private-inv') {
        const password = prompt("Enter Password for Private Inventory:");
        if (password !== "admin123") {
            alert("Incorrect Password!");
            showView('dashboard');
            return;
        }
        renderPrivateInventory();
    } else if (viewId === 'public-comp') {
        renderPublicCompanies();
    }
}

function renderPrivateInventory() {
    const container = document.getElementById('inv-content');
    container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Count</th>
                    <th>Item Name</th>
                    <th>Quantity</th>
                    <th>Location</th>
                    <th>Price</th>
                </tr>
            </thead>
            <tbody>
                <tr><td>1</td><td>Paracetamol</td><td>500</td><td>Shelf A</td><td>10 EGP</td></tr>
                <tr><td>2</td><td>Amoxicillin</td><td>200</td><td>Shelf B</td><td>50 EGP</td></tr>
            </tbody>
        </table>
    `;
}

function renderPublicCompanies() {
    const container = document.getElementById('comp-content');
    container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Count</th>
                    <th>Company Name</th>
                    <th>Return Date</th>
                </tr>
            </thead>
            <tbody>
                <tr><td>1</td><td>Pharma Corp</td><td>2027-01-15</td></tr>
                <tr><td>2</td><td>Nour Medical</td><td>2027-01-20</td></tr>
            </tbody>
        </table>
    `;
}
